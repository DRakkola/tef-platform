# TEF on Hostinger

OpenShip Desktop on the Mac manages the live `tef-private` project on
`TEF Hostinger`. Its Services view manages `tef-api`, `tef-web`,
`tef-cache`, `tef-worker`, `tef-beat` and `tef-caddy`.
Each service uses a Linux AMD64 image pinned by digest. The registry
listens on VPS loopback at `127.0.0.1:15873`. The private gateway and Supabase
remain under Compose. Caddy handles public HTTPS.

## Build on the Mac

Run the release checks before publishing. From the repository root, set
`RELEASE` to a unique version and supply only the self-hosted **publishable**
key as `VITE_SUPABASE_ANON_KEY`. Vite makes this key visible to the browser.

```sh
docker buildx build --platform linux/amd64 --load -t "tef-api:${RELEASE:?}" apps/api
docker buildx build --platform linux/amd64 --load -t "tef-web:${RELEASE:?}" \
  --build-arg NGINX_CONFIG=nginx.hostinger.conf --build-arg VITE_SUPABASE_ANON_KEY apps/web
```

## Prepare the private target

- Use the isolated OpenShip project `tef-private`. Its bridge must be
  `openship-tef-private`. The independent `support.yaml` connects this bridge
  to `tef-supabase_default` through `tef-gateway`.
  Supply `credentials/redis.conf` readable by Redis with authentication,
  no eviction and append-only persistence. Keep all credentials on the VPS.
- Pre-provision the project's `runtime`, `tls` and `schedule` volumes. The
  runtime file `runtime.env` must be mode 0600 and owned by UID 10001.
  Use a restricted PostgreSQL account at `tef-gateway:5432`, a fresh TEF
  signing secret, Redis URLs at `tef-cache:6379` with separate database
  numbers, and an explicit JSON origin allowlist. Start with a small database
  pool. Set `SUPABASE_URL=http://tef-gateway:8000`, `SUPABASE_PUBLIC_URL`
  to the private HTTPS frontend origin, the two self-hosted Supabase API
  keys and `STORAGE_BUCKET_NAME` to the approved private bucket. Keep
  Stripe in test mode. Limit scheduled tasks to the approved release list.
- Give UID 10001 write access to the schedule volume. Only Nginx needs
  `public.crt` and `private.key` in the TLS volume. Keep Studio stopped.

## Bootstrap and migrations

Use a separate disposable database for an empty rehearsal. Never run the
historical initial migrations against a populated Cloud database. Keep open
signup off until the Auth trigger is corrected and verified.

After pushing the images to the private registry, set `API_IMAGE` and
`WEB_IMAGE` to the resulting immutable image references. Use the release
image containing the current Alembic revision for the migration job.

```sh
docker compose -f support.yaml up -d --wait
docker run --rm --network openship-tef-private \
  -v "$PWD/credentials/migration.env:/run/tef/migration.env:ro" \
  "${API_IMAGE:?}" python -m app.cli.private_release migrate
```

The migration file uses the same required settings plus `DIRECT_DATABASE_URL`.
Mount it only for the one-off job. Stop on failure. Review the import,
mounts and loopback binding in OpenShip before deploying. Check readiness,
login, both queues, signed media and WebSockets through SSH. Never start
a second scheduler against the same database during a cutover.

## Public domain

The Hostinger VPS serves `https://www.prepyourtef.com`. The OpenShip service
`tef-caddy` uses the checked-in Caddyfile and two persistent volumes
`caddy-data:/data` and `caddy-config:/config`. Publish TCP
`0.0.0.0:80:80` and `0.0.0.0:443:443`. Omitted host addresses bind to
loopback in OpenShip. Keep automatic HTTPS enabled and preserve /data.
The VPS firewall allows only these two forwarded ports to this bridge.
If recreating the network, update the bridge name in
`/etc/tef/container-firewall.nft`, validate it and reload
`tef-container-firewall`. The original systemd Caddy service is disabled.

Redis uses private port 6379 with `queue:/data` and
`cache-config:/run/tef:ro`. Keep the original Compose Redis stopped.
Worker and Beat share `runtime:/run/tef:ro` and use the API image digest.
Beat also needs `schedule:/var/lib/tef-beat`. These volumes have the
`openship-tef-private-` prefix. Keep the worker and API copies of
runtime.env synchronized during credential rotation.

OpenShip mounts the existing `tef-private_runtime` and `tef-private_tls`
volumes read-only at `/run/tef` in the API and web containers respectively.
Keep namespacing off for these two adopted services only. The web service mounts the contents of
`apps/web/nginx.hostinger.conf` at `/etc/nginx/conf.d/default.conf` with
the upstream changed from `api:8000` to `tef-api:8000`. Its published
ports are `127.0.0.1:18081:8080` and `127.0.0.1:18446:8443`. The API
maps both domain names to `host-gateway`. Leave OpenShip public routing
off so Caddy retains ownership of ports 80 and 443.

## Roll back the application to the previous Compose release

The original Compose web and API containers are stopped. They share the
VPS database with the OpenShip release. Confirm schema compatibility before
rollback. Run these commands on the VPS as the deployment administrator.

```sh
set -e
cd ~/tef-private
docker compose -p tef-private -f application.yaml -f compose.domain.yaml start api web
curl --retry 12 --retry-all-errors --retry-delay 2 -fsS http://127.0.0.1:18080/health/ready
sudo caddy validate --adapter caddyfile --config "$PWD/Caddyfile.compose"
sudo install -m 644 Caddyfile.compose /etc/caddy/Caddyfile
docker stop openship-tef-private-tef-caddy
sudo systemctl enable --now caddy
curl -fsS https://www.prepyourtef.com/health/ready
```

Use the www HTTPS origin for API CORS, signed media and Supabase Auth
redirects. Admin services remain behind SSH. The public deployment uses
the imported VPS copy. Reconcile writes on each installation before the
final cutover or any rollback.

## Verification on December 19, 2026

The legacy hostname `tef-platform-web-ksr4.vercel.app` returns HTTP 307
to www with paths and query strings preserved. OpenShip reported all six
production services healthy. Login and profile retrieval passed after the
Caddy switch. The previous containers drained and stopped.

Both hostnames passed public TLS validation. The apex redirects to www and
preserves the path. Caddy is enabled at boot with certificate maintenance
active. Hostinger permits SSH from the administration IP only. Update that
rule in hPanel if the Mac's public IP changes.

The VPS imported 10 Auth accounts and identities. A second copy brought the
total to 19,493 application records across 142 tables and 180 private media
objects (117,334,965 bytes). The comparison preserved newer VPS login
timestamps and sessions. Alembic 0070 limits privileged role assignment to
app metadata. Sign-in, profile retrieval, signed audio and byte ranges passed.
Anonymous profile, WebSocket and unsigned audio access were denied.

The original services can still receive writes. Compare both databases and
storage again before cutover. The VPS currently uses Mailpit, closed signup
and disabled checkout. Redis migrated from an offline AOF copy and
denied unauthenticated requests. One worker listens on `celery` and
`listening_audio`. One Beat schedules learning projection, simulation
reservation release and four practice cleanup tasks. The worker processed
scheduled jobs. Gemini model discovery passed from the API container.
Both certificate serials matched the pre-switch values in staging.
Caddy reported active automatic maintenance. An empty
`CELERY_BEAT_TASKS` setting loads the full schedule, so configure an explicit
task list before starting Beat. Encrypted off-site recovery remains pending.

## Automatic releases under review

OpenShip Desktop has no connected GitHub App or reachable push webhook.
The standalone workflow in `tef-main.yml` passed OpenShip preview. It reads
only the main revision every five minutes. The proposed runner has no
SSH credentials, Docker socket or access to TEF volumes. The workflow has
not been activated.

The Mac release helper expects the approved commit as its sole argument
and a private config.json alongside the installed script with organization,
project, server, destination and approvedAlembicTree. Use the tree ID for
apps/api/alembic from the reviewed release. The helper uses a clean clone,
checks main again before rollout and publishes only the API and web images.
Its four-service rollout includes both Celery processes. A failed deployment
or health check triggers rollback. Inspect unresolved deployments manually.
The current project uses a mounted Nginx config. Review configuration and
database migrations separately before changing the approved release.

The Mac helper read service health via authenticated OpenShip MCP. The
rollout and rollback passed simulated tests only. The release gates are
blocked by five historical Gitleaks matches and 215 baseline Ruff findings.
The public main branch at 97c7aef also lacks the Hostinger runtime changes.
The live images remain pinned.
