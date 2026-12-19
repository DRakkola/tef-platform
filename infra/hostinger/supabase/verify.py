"""Read-only check for TEF's private Supabase installation, run on the VPS."""

import http.client
import json
import ssl
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CORE = {"db", "auth", "storage", "rest", "api-gw", "private", "mailpit"}


def compose(*args: str) -> str:
    return subprocess.check_output(["docker", "compose", *args], cwd=ROOT, text=True)


def require(condition: bool, description: str) -> None:
    if not condition:
        raise SystemExit(f"Check failed — {description}")


def main() -> None:
    for name in (".env", "tls/private.key"):
        require((ROOT / name).stat().st_mode & 0o077 == 0, f"{name} permissions")

    # Resolved Compose output contains credentials. Keep it in memory only.
    config = json.loads(compose("--profile", "studio", "config", "--format", "json"))
    services = config["services"]
    require(config["name"] == "tef-supabase", "wrong Compose project")
    require(config["networks"]["default"]["internal"], "network isolation")
    require(set(services) == CORE | {"studio", "meta", "admin"}, "service inventory")
    for name, service in services.items():
        require("@sha256:" in service["image"], f"{name} image pin")
        ports = [(p["host_ip"], p["published"]) for p in service.get("ports", [])]
        port = {"private": "18444", "admin": "18445"}.get(name)
        require(ports == ([("127.0.0.1", port)] if port else []), f"{name} bindings")
        if name not in CORE:
            require(service.get("profiles") == ["studio"], f"{name} on demand")
            require(service.get("restart") == "no", f"{name} reboot behavior")
    auth = services["auth"]["environment"]
    require(auth["GOTRUE_SMTP_HOST"] == "mailpit", "private email capture")
    require(auth["GOTRUE_DISABLE_SIGNUP"] == "true", "signup closed")
    require(
        services["storage"]["environment"]["STORAGE_BACKEND"] == "file", "disk storage"
    )
    for name in (
        "SUPABASE_PUBLISHABLE_KEY",
        "SUPABASE_SECRET_KEY",
        "DASHBOARD_PASSWORD",
    ):
        require(bool(services["api-gw"]["environment"].get(name)), f"{name} present")

    rows = compose("--profile", "studio", "ps", "--format", "json").splitlines()
    status = {row["Service"]: row["Health"] for row in map(json.loads, rows)}
    require(set(status) == CORE, "expected core services only, stop Studio after use")
    require(all(value == "healthy" for value in status.values()), "container health")
    version = compose(
        "exec",
        "-T",
        "db",
        "psql",
        "-XAt",
        "-U",
        "postgres",
        "-c",
        "SHOW server_version",
    )
    require(version.startswith("17."), "PostgreSQL major version")
    context = ssl.create_default_context(cafile=str(ROOT / "tls/public.crt"))
    key = services["api-gw"]["environment"]["SUPABASE_PUBLISHABLE_KEY"]
    for path, headers, expected in (
        ("/auth/v1/health", {}, 401),
        ("/auth/v1/health", {"apikey": key}, 200),
        ("/rest/v1/", {"apikey": key}, 404),
        ("/", {}, 404),
    ):
        client = http.client.HTTPSConnection(
            "127.0.0.1", 18444, context=context, timeout=8
        )
        try:
            client.request("GET", path, headers=headers)
            require(
                client.getresponse().status == expected, f"{path} expected {expected}"
            )
        finally:
            client.close()
    print(
        f"PASS — PostgreSQL {version.strip()}, seven healthy services, private TLS and routes"
    )


if __name__ == "__main__":
    main()
