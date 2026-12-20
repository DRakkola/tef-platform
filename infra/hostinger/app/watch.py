"""Accept a successful OpenShip schedule receipt once per verified Git revision."""

import datetime
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from release import ROOT, Desktop, head, release


def candidate(client, config):
    runs = client.call(
        "get_actions_runs", query={"workflowId": config["workflow"], "limit": 6}
    )
    for run in runs:
        if run["workflowId"] != config["workflow"] or run["eventName"] != "schedule":
            continue
        if run["status"] in ("running", "queued"):
            continue
        if run["status"] != "success" or run.get("untrusted") or len(run["jobs"]) != 1:
            return None
        job = run["jobs"][0]
        if job["status"] != "success" or job["runnerId"] != config["runner"]:
            return None
        result = client.call("get_actions_jobs_by_id_events", id=job["id"])
        if not result["complete"]:
            return None
        revisions = [
            match[1]
            for event in result["events"]
            if (
                match := re.fullmatch(
                    r"TEF_MAIN=([a-f0-9]{40})\s*", event.get("message", "")
                )
            )
        ]
        if len(revisions) != 1:
            return None
        return revisions[0], run["number"]
    return None


def save(path: Path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def check(config, inspect=False):
    desktop = Desktop(config["organization"])
    try:
        receipt = candidate(desktop, config)
    finally:
        desktop.close()
    if not receipt:
        print("Waiting for successful scheduled OpenShip run")
        return
    sha, number = receipt
    path = ROOT / "state.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    if not inspect and state.get("deployed") == sha:
        return
    if not inspect and state.get("attempt") == sha:
        if state.get("phase") in ("review", "deploying"):
            return
        if time.time() - state["started"] < 1800:
            return
    print(f"OpenShip run {number} selected {sha}", flush=True)
    if head() != sha:
        print("Waiting for OpenShip to check the latest main")
        return
    if inspect:
        print("Confirmed GitHub main. Inspection only.")
        return

    def mark(phase):
        state["phase"] = phase
        save(path, state)

    state.update(run=number, attempt=sha, started=time.time())
    mark("building")
    try:
        notice = release(config, sha, before_deploy=lambda: mark("deploying"))
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
        # An ambiguous deployment result needs inspection before automatic retry.
        mark("review" if state["phase"] == "deploying" else "retry")
        raise
    if notice:
        state["pendingMigrationReview"] = notice
    else:
        state.pop("pendingMigrationReview", None)
    state["deployed"] = sha
    mark("healthy")
    print(f"Verified deployment of {sha}")


if __name__ == "__main__":
    os.umask(0o077)
    with (ROOT / "watch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (ROOT / "release.log").exists() and (
            ROOT / "release.log"
        ).stat().st_size > 5000000:
            (ROOT / "release.log").replace(ROOT / "previous.log")
        print(datetime.datetime.now(datetime.timezone.utc).isoformat(), flush=True)
        check(json.loads((ROOT / "config.json").read_text()), "--inspect" in sys.argv)
