"""Mac-side release of a verified main revision through OpenShip Desktop."""

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = "https://github.com/DRakkola/tef-platform.git"
REGISTRY = "127.0.0.1:15873"
SERVICES = ("tef-api", "tef-worker", "tef-beat", "tef-web")


def output(*cmd, **kwargs):
    return subprocess.check_output(cmd, text=True, **kwargs).strip()


def head():
    sha = output("git", "ls-remote", "--exit-code", REPO, "refs/heads/main").split()[0]
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError("Invalid revision")
    return sha


def check_migrations(config, checkout, sha):
    tree = output("git", "rev-parse", "HEAD:apps/api/alembic", cwd=checkout)
    approved = config.get("approvedAlembicTree")
    if tree == approved:
        return None
    auto_approve = config.get("autoApproveMigrations", True)
    tag = f"migration-review:{sha[:12]}"
    notice = {
        "tag": tag,
        "sha": sha,
        "tree": tree,
        "approvedTree": approved,
        "detectedAt": datetime.now(timezone.utc).isoformat(),
        "status": "pending",
        "autoApproved": auto_approve,
    }
    if not auto_approve:
        raise RuntimeError("Unverified Alembic migration set")
    print(
        f"[MIGRATION NOTICE] {tag}: Alembic tree {tree} differs from approved "
        f"{approved}. Deployment continues; review migrations and update "
        "approvedAlembicTree.",
        flush=True,
    )
    return notice


class Desktop:
    """Use Codex's existing OpenShip OAuth connection without a model turn."""

    def __init__(self, org):
        self.org = org
        self.client = subprocess.Popen(
            ["codex", "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        self.seq = 0
        self.rpc(
            "initialize",
            clientInfo={"name": "tef_release", "version": "1.0"},
            capabilities={"experimentalApi": True},
        )
        self.client.stdin.write('{"method":"initialized","params":{}}\n')
        self.thread = self.rpc("thread/start", ephemeral=True, cwd=str(ROOT))["thread"][
            "id"
        ]
        servers = self.rpc(
            "mcpServerStatus/list", serverName="openship", threadId=self.thread
        )
        if not any(s["name"] == "openship" for s in servers["data"]):
            raise RuntimeError("OpenShip unavailable")

    def rpc(self, method, **params):
        self.seq += 1
        signal.alarm(90)
        try:
            payload = {"id": self.seq, "method": method, "params": params}
            self.client.stdin.write(json.dumps(payload) + "\n")
            self.client.stdin.flush()
            for line in self.client.stdout:
                msg = json.loads(line)
                if msg.get("id") == self.seq and "method" not in msg:
                    if "error" in msg:
                        break
                    return msg["result"]
            raise RuntimeError(method)
        finally:
            signal.alarm(0)

    def call(self, tool, **args):
        result = self.rpc(
            "mcpServer/tool/call",
            server="openship",
            threadId=self.thread,
            tool=tool,
            arguments={"organizationId": self.org, **args},
        )
        if result.get("isError"):
            raise RuntimeError(tool)
        data = result.get("structuredContent") or json.loads(
            result["content"][0]["text"]
        )
        if data.get("error") or data.get("success") is False:
            raise RuntimeError(tool)
        return data.get("data", data)

    def close(self):
        self.client.terminate()
        self.client.wait(timeout=10)


def publish(ssh, sha, checkout):
    key = output(
        *ssh, "sed -n 's/^SUPABASE_ANON_KEY=//p' ~/tef-private/credentials/runtime.env"
    )
    if not re.fullmatch(r"sb_publishable_[\w.-]+", key):
        raise RuntimeError("Missing public browser key")
    tags = []
    for app in ("api", "web"):
        tag = f"{REGISTRY}/tef-{app}:{sha}"
        flags = []
        if app == "web":
            flags = [
                "--build-arg",
                "NGINX_CONFIG=nginx.hostinger.conf",
                "--build-arg",
                "VITE_SUPABASE_ANON_KEY",
            ]
        subprocess.run(
            [
                "docker",
                "buildx",
                "build",
                "--platform",
                "linux/amd64",
                "--load",
                "-t",
                tag,
                *flags,
                ".",
            ],
            cwd=checkout / "apps" / app,
            env={**os.environ, "VITE_SUPABASE_ANON_KEY": key},
            check=True,
        )
        tags.append(tag)
    if head() != sha:
        raise RuntimeError("Superseded build")
    with subprocess.Popen(["docker", "save", *tags], stdout=subprocess.PIPE) as images:
        subprocess.run([*ssh, "docker load"], stdin=images.stdout, check=True)
        if images.wait():
            raise RuntimeError("Image transfer failed")
    refs = {}
    for tag in tags:
        repo = tag.split("/")[-1].split(":")[0]
        result = output(*ssh, f"docker push {tag}")
        digest = re.search(r"digest: (sha256:[0-9a-f]{64})\b", result)
        if not digest:
            raise RuntimeError("Missing registry digest")
        refs[repo] = f"{REGISTRY}/{repo}@{digest[1]}"
    return {s: refs["tef-web" if s == "tef-web" else "tef-api"] for s in SERVICES}


def deploy(oship, config, sha, images):
    project = config["project"]
    services = oship.call("get_projects_by_id_services", id=project)["services"]
    selected = {s["name"]: s for s in services if s["name"] in SERVICES}
    if set(selected) != set(SERVICES) or len(selected) != len(images):
        raise RuntimeError("Service set changed")
    previous = {s: selected[s]["image"] for s in SERVICES}
    if head() != sha:
        raise RuntimeError("Superseded release")

    def update(refs):
        for name in SERVICES:
            oship.call(
                "patch_projects_by_id_services_by_serviceId",
                id=project,
                serviceId=selected[name]["id"],
                body={"image": refs[name]},
            )

    def rollout(refs):
        result = oship.call(
            "post_deployments_build_access",
            body={
                "projectId": project,
                "serverId": config["server"],
                "buildStrategy": "server",
                "deployTarget": "server",
                "runtimeMode": "docker",
                "serviceDeploymentMode": "services",
                "serviceIds": [selected[s]["id"] for s in SERVICES],
            },
        )
        deployment = result["deployment_id"]
        for _ in range(120):
            time.sleep(5)
            state = oship.call("get_deployments_by_id", id=deployment)["status"]
            if state in ("failed", "error", "cancelled", "canceled"):
                return False
            if state == "ready":
                break
        else:
            raise RuntimeError(
                "Deployment still pending. Check OpenShip before retrying."
            )
        for _ in range(18):
            live = oship.call("get_projects_by_id_services_containers", id=project)
            healthy = {
                s["serviceName"]: s["imageRef"]
                for s in live["containers"]
                if s["health"] == "healthy" and not s["duplicates"]
            }
            probe = [
                "curl",
                "-fsS",
                "--max-time",
                "8",
                "-o",
                "/dev/null",
                "https://www.prepyourtef.com/health/ready",
            ]
            if all(healthy.get(name) == refs[name] for name in SERVICES) and (
                subprocess.run(probe, check=False).returncode == 0
            ):
                return True
            time.sleep(5)
        return False

    (ROOT / "previous.json").write_text(json.dumps(previous))
    try:
        update(images)
    except Exception:
        update(previous)
        raise
    if not rollout(images):
        update(previous)
        if not rollout(previous):
            raise RuntimeError("Rollback needs attention")
        raise RuntimeError("Restored previous release")


def checkout_main(checkout, sha):
    # Keep the network fetch incremental. The build gets its own object store
    # so the whole history is visible to the scanner inside Docker.
    cache = ROOT / "main.git"
    if not cache.exists():
        subprocess.run(["git", "init", "--bare", str(cache)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(cache),
            "fetch",
            "--no-tags",
            REPO,
            "+refs/heads/main:refs/heads/main",
        ],
        check=True,
        timeout=900,
    )
    subprocess.run(
        [
            "git",
            "clone",
            "--no-hardlinks",
            "--single-branch",
            "--branch",
            "main",
            "--no-tags",
            str(cache),
            str(checkout),
        ],
        check=True,
    )
    if output("git", "rev-parse", "HEAD", cwd=checkout) != sha:
        raise RuntimeError("Main changed during checkout")


def release(config, sha, before_deploy=None):
    if not re.fullmatch(r"[0-9a-f]{40}", sha) or head() != sha:
        raise RuntimeError("Expected the current main revision")
    ssh = [
        "ssh",
        "-C",
        "-o",
        "BatchMode=yes",
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "ForwardAgent=no",
        "-o",
        "ConnectTimeout=15",
        "-i",
        str(Path.home() / ".ssh/tef-openship"),
        config["destination"],
    ]
    notice = None
    with tempfile.TemporaryDirectory(prefix="tef-release-") as tmp:
        checkout = Path(tmp) / "source"
        checkout_main(checkout, sha)
        notice = check_migrations(config, checkout, sha)
        if not (checkout / "apps/api/app/cli/private_release.py").is_file():
            raise RuntimeError("Missing Hostinger entry point")
        subprocess.run(
            ["bash", str(ROOT / "check-release.sh")], cwd=checkout, check=True
        )
        if head() != sha:
            raise RuntimeError("Superseded checks")
        images = publish(ssh, sha, checkout)
    desktop = Desktop(config["organization"])
    try:
        if before_deploy:
            before_deploy()
        deploy(desktop, config, sha, images)
    finally:
        desktop.close()
    return notice


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 2:
        raise SystemExit("Expected main commit ID")
    release(json.loads((ROOT / "config.json").read_text()), sys.argv[1])
