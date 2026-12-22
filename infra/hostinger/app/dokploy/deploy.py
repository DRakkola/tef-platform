"""Release the latest GitHub main through the two production Dokploy stacks."""

import fcntl
import json
import os
import re
import subprocess
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path("/var/lib/tef-dokploy-release")
SOURCE = ROOT / "source"
REPO = "https://github.com/DRakkola/tef-platform.git"
REGISTRY = "127.0.0.1:15873"
ROLES = {
    "web_id": {"dokploy-tef-api": "api", "dokploy-tef-web": "web"},
    "jobs_id": {"dokploy-tef-worker": "api", "dokploy-tef-beat": "api"},
}
READY = "https://www.prepyourtef.com/health/ready"


def output(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs).strip()


def save(name, data):
    path = ROOT / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def head():
    sha, ref = output("git", "ls-remote", "--exit-code", REPO, "refs/heads/main").split()
    if ref != "refs/heads/main" or not re.fullmatch("[a-f0-9]{40}", sha):
        raise RuntimeError("Unexpected GitHub revision")
    return sha


def request(settings, endpoint, data=None, **query):
    url = "http://127.0.0.1:3000/api/" + endpoint
    if query:
        url += "?" + urlencode(query)
    body = None if data is None else json.dumps(data).encode()
    headers = {"x-api-key": settings["dokploy_key"], "Content-Type": "application/json"}
    for attempt in range(4):
        try:
            with urlopen(Request(url, data=body, headers=headers), timeout=45) as response:
                raw = response.read()
            return json.loads(raw) if raw else None
        except HTTPError as exc:
            if exc.code != 429 or attempt == 3:
                raise
            delay = exc.headers.get("Retry-After", "")
            time.sleep(min(65, int(delay)) if delay.isdigit() else 30)


@contextmanager
def registry_tunnel():
    args = ["ssh", "-NT", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o",
            "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={ROOT}/known_hosts",
            "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=15",
            "-i", str(ROOT / "registry_key"), "-L", f"{REGISTRY}:{REGISTRY}",
            "tef-registry-push@100.107.75.86"]
    with subprocess.Popen(args) as tunnel:
        try:
            for _ in range(20):
                if tunnel.poll() is not None:
                    raise RuntimeError("Registry SSH tunnel failed")
                try:
                    with urlopen(f"http://{REGISTRY}/v2/", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(1)
            else:
                raise RuntimeError("Registry unavailable")
            yield
        finally:
            tunnel.terminate()


def build(settings, sha):
    tags = {kind: f"{REGISTRY}/tef-{kind}:{sha}" for kind in ("api", "web")}
    for kind, tag in tags.items():
        args = ["docker", "build", "--platform", "linux/amd64", "--label",
                f"org.opencontainers.image.revision={sha}", "-t", tag]
        if kind == "web":
            args += ["--build-arg", "NGINX_CONFIG=nginx.hostinger.conf",
                     "--build-arg", "VITE_SUPABASE_ANON_KEY"]
        subprocess.run([*args, str(SOURCE / "apps" / kind)], check=True,
                       env={**os.environ, "VITE_SUPABASE_ANON_KEY": settings["browser_key"]})
    refs = {}
    with registry_tunnel():
        for kind, tag in tags.items():
            result = output("docker", "push", tag)
            match = re.search(r"digest: (sha256:[a-f0-9]{64})\b", result)
            if not match:
                raise RuntimeError(f"Missing registry digest for {kind}")
            refs[kind] = f"{REGISTRY}/tef-{kind}@{match[1]}"
    for tag in tags.values():
        subprocess.run(["docker", "image", "rm", tag], check=True)
    return refs


def stack(settings, key):
    record = request(settings, "compose.one", composeId=settings[key])
    if record["serverId"] != settings["server_id"] or record["sourceType"] != "raw":
        raise RuntimeError("Production compose target changed")
    return record, json.loads(record["composeFile"])


def images(compose, key):
    return {role: compose["services"][role]["image"] for role in ROLES[key]}


def healthy(settings, app_name, expected):
    containers = request(settings, "docker.getContainersByAppNameMatch",
                         serverId=settings["server_id"], appName=app_name, appType="docker-compose")
    by_name = {c["name"]: c for c in containers}
    for role, image in expected.items():
        container = by_name.get(f"{app_name}-{role}-1")
        if not container or container["state"] != "running" or "(healthy)" not in container["status"]:
            return False
        info = request(settings, "docker.getConfig", serverId=settings["server_id"],
                       containerId=container["containerId"])
        if info["Config"]["Image"] != image:
            return False
    return True


def rollout(settings, key, wanted, previous, title):
    record, compose = stack(settings, key)
    if images(compose, key) not in (previous, wanted):
        raise RuntimeError("Production images were edited outside this release")
    for role, image in wanted.items():
        compose["services"][role]["image"] = image
    resource = {"composeId": settings[key]}
    request(settings, "compose.update", {**resource, "composeFile": json.dumps(compose, indent=2)})
    request(settings, "compose.deploy", {**resource, "title": title})
    deadline = time.monotonic() + 480
    while time.monotonic() < deadline:
        history = request(settings, "deployment.allByCompose", **resource)
        deployment = next((d for d in history if d["title"] == title), None)
        if deployment and deployment["status"] == "error":
            raise RuntimeError(f"Dokploy deployment failed: {title}")
        if deployment and deployment["status"] == "done":
            if healthy(settings, record["appName"], wanted):
                with urlopen(READY, timeout=10) as probe:
                    if probe.status == 200:
                        return
        time.sleep(5)
    raise RuntimeError(f"Deployment health timeout: {title}")


def restore(settings, transaction):
    for key in reversed(transaction["started"]):
        rollout(settings, key, transaction["old"][key], transaction["new"][key],
                f"Restore before {transaction['sha'][:12]} {uuid.uuid4().hex[:8]}")
    (ROOT / "transaction.json").unlink()
    print("Restored previous production images", flush=True)


def release(settings):
    statefile = ROOT / "state.json"
    state = json.loads(statefile.read_text()) if statefile.exists() else {}
    pending = ROOT / "transaction.json"
    if pending.exists():
        transaction = json.loads(pending.read_text())
        if state.get("deployed") == transaction["sha"]:
            pending.unlink()
        else:
            restore(settings, transaction)
    sha = head()
    if sha == state.get("deployed"):
        return
    if sha == state.get("attempt") and time.time() - state["started"] < 1800:
        return
    state.update(attempt=sha, started=time.time(), phase="checking")
    save("state.json", state)
    print(f"Checking main {sha}", flush=True)
    if not SOURCE.exists():
        subprocess.run(["git", "clone", REPO, SOURCE], check=True)
    subprocess.run(["git", "-C", SOURCE, "fetch", "--prune", "origin"], check=True)
    subprocess.run(["git", "-C", SOURCE, "checkout", "--detach", sha], check=True)
    tree = output("git", "-C", SOURCE, "rev-parse", "HEAD:apps/api/alembic")
    if state.get("alembic_tree") and state["alembic_tree"] != tree:
        state["migration_notice"] = {"sha": sha, "previous": state["alembic_tree"], "current": tree}
        save("state.json", state)
        print("Alembic tree changed. Review and apply the schema migration separately.", flush=True)
    checked = ROOT / "checked"
    if not checked.exists() or checked.read_text().strip() != sha:
        subprocess.run(["bash", Path(__file__).with_name("check.sh"), SOURCE], check=True)
        checked.write_text(sha + "\n")
    refs = build(settings, sha)
    if head() != sha:
        print("A newer main revision is available", flush=True)
        return
    transaction = {"sha": sha, "old": {}, "new": {}, "started": []}
    for key, roles in ROLES.items():
        record, compose = stack(settings, key)
        transaction["old"][key] = images(compose, key)
        if not healthy(settings, record["appName"], transaction["old"][key]):
            raise RuntimeError("Production stack is not running its configured healthy images")
        transaction["new"][key] = {role: refs[kind] for role, kind in roles.items()}
    state.update(phase="deploying")
    save("state.json", state)
    try:
        for key in ROLES:
            if head() != sha:
                raise RuntimeError("Superseded revision")
            transaction["started"].append(key)
            save("transaction.json", transaction)
            rollout(settings, key, transaction["new"][key], transaction["old"][key],
                    f"GitHub main {sha[:12]} {uuid.uuid4().hex[:8]}")
    except Exception:
        if pending.exists():
            restore(settings, transaction)
        raise
    save("previous.json", transaction)
    state.update(deployed=sha, phase="healthy", images=refs, alembic_tree=tree)
    save("state.json", state)
    pending.unlink()
    print(f"Released {sha} and verified production", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    with (ROOT / "release.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            release(json.loads((ROOT / "settings.json").read_text()))
        except Exception as exc:
            path = ROOT / "state.json"
            if path.exists():
                state = json.loads(path.read_text())
                phase = "rollback pending" if (ROOT / "transaction.json").exists() else "failed"
                state.update(phase=phase, error=type(exc).__name__)
                save("state.json", state)
            raise
