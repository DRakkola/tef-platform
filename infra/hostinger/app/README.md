# TEF on Hostinger

## Production in Dokploy

Since December 21, 2026, the `production` environment of the **TEF Platform**
project in Dokploy manages two Compose deployments on the Hostinger VPS.
**TEF web and API** serves the SPA and FastAPI. **TEF queue and scheduler**
runs Redis, one Celery worker and one Beat scheduler using the existing queue
and schedule volumes. Supabase and the private gateway run in their existing
Compose projects.

Traefik serves `prepyourtef.com` and `www.prepyourtef.com`. Each domain
uses Dokploy's Let's Encrypt provider and routes to the web container on port
8080. Nginx redirects the apex to www and preserves the request URI.
Certificate state persists at `/etc/dokploy/traefik/dynamic/acme.json` on
the VPS. Preserve this mode-0600 file across proxy updates. Traefik uses
`dokploy-network` to reach the web container. The VPS firewall permits public
TCP 80 and 443 to the Docker bridge used by its published ports.

The production Compose definitions in Dokploy pin images by digest. For a
release, publish checked Linux AMD64 images to the existing VPS registry at
`127.0.0.1:15873`. Update the web image in the first deployment and use the
same API digest for API, worker and Beat across both deployments. Before
redeploying, review and apply pending Alembic migrations with the target
API image using the one-off job under **Bootstrap and migrations** below.
The API, worker and Beat check the database revision at startup. A mismatch
stops the process and logs the database and image revisions. Check both
revisions when selecting a rollback image. The former Mac release
watcher targets OpenShip and should stay off.

For rollback to the December 21 cutover images, the six stopped OpenShip
containers and Caddy certificate volumes are retained. Check schema
compatibility if a later release has run migrations. On the VPS, run
`sudo /root/tef-dokploy-handoff/rollback.sh --restore-openship`.
It stops Traefik and the Dokploy background services, starts the original
containers with the current data volumes, restores the Caddy firewall
rules and checks HTTPS readiness. Verify the public redirect, worker queues
and scheduler after rollback.

## Previous OpenShip deployment

The sections below describe the previous deployment and its recovery path.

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

### Student checkout in the Stripe sandbox

Use the same Stripe sandbox for the monthly EUR prices, API key and
webhook endpoint. Register the events in the
[billing guide](../../../docs/BILLING_SYSTEM_GUIDE.md) at
`https://www.prepyourtef.com/api/v1/billing/webhooks/stripe`. Each endpoint
has its own signing secret, even when two deployments use the same sandbox.

Set `PAYMENT_PROVIDER=stripe`, `STRIPE_TEST_MODE_ONLY=true`,
`BILLING_PRODUCTION_ENABLED=false` and `LEARNING_PAID_PACKAGES_ENABLED=true`
in the protected runtime configuration. Supply `STRIPE_SECRET_KEY`, the
endpoint's `STRIPE_WEBHOOK_SECRET` and the SKU-to-price mapping in
`STRIPE_LEARNING_PRICE_IDS`. Apply these settings to the source runtime file
and both mounted copies. Restart the API, worker and Beat to load them.

Verify that `/api/v1/system/release` reports `live: false` and that all
three plans at `/api/v1/learning/packages` have a checkout price ID.
Complete a test-card purchase as a student. The student's order should
be paid and their subscription active after the webhook arrives.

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
storage again before cutover. At cutover the VPS used Mailpit, with signup
closed and checkout disabled. Student checkout was enabled in the Stripe
sandbox on December 21. Redis migrated from an offline AOF copy and
denied unauthenticated requests. One worker listens on `celery` and
`listening_audio`. One Beat schedules learning projection, simulation
reservation release and four practice cleanup tasks. The worker processed
scheduled jobs. Gemini model discovery passed from the API container.
Both certificate serials matched the pre-switch values in staging.
Caddy reported active automatic maintenance. An empty
`CELERY_BEAT_TASKS` setting loads the full schedule, so configure an explicit
task list before starting Beat. Encrypted off-site recovery remains pending.

## Previous OpenShip automatic releases

OpenShip Desktop runs the standalone workflow in `tef-main.yml` every
five minutes while the Mac is awake. A restricted Linux container reads
the public main branch. It has no Docker socket or deployment credentials.
The runner needs SSH from the Mac to Hostinger. Confirm the source IP
allowlist if Actions reports connection timeouts.

The user LaunchAgent `com.prepyourtef.release` checks for scheduled runs
every two minutes. The installed copy lives in
`~/Library/Application Support/TEF Release`. Check `release.log` and
`state.json` there. Keep Docker Desktop and OpenShip open. The watcher
accepts a single commit ID from the configured runner and confirms it
against GitHub. Manual runs, forks, stale revisions and duplicate releases
cannot trigger a rollout. GitHub-hosted Actions are independent.

The Mac keeps Git objects in main.git and fetches main from GitHub on every new build.
Migration tree differences are auto-approved by default. Each mismatch prints
a [MIGRATION NOTICE] to release.log and records pendingMigrationReview in
state.json for later revisions. Set autoApproveMigrations to false in the
private config to restore strict blocking. Review migrations separately and
update approvedAlembicTree in the private config after the one-off migration.
The full main history scan uses five
exact historical fingerprints in .gitleaksignore. They identify browser
anon keys, a documentation placeholder and an intentionally invalid test
secret. No path or rule is excluded. Backend and web checks run in parallel.
The Mac builds linux/amd64 images and sends them by SSH to the private
registry. OpenShip updates the API, worker, Beat and web service by digest.
Redis, Caddy and Supabase stay outside this rollout.

A failed build retries after 30 minutes. If a rollout fails its health
checks, the helper attempts to restore the four prior digests. For
`review` or an interrupted `deploying` state, compare the OpenShip
deployment with `previous.json` before retrying. An unchanged commit is
never automatically promoted again after an ambiguous deployment.
The watcher runs the locally installed scripts. Review and reinstall
automation changes separately. Run `python3 -B -m unittest test_release`
from this directory to test event validation, migration notices and simulated
rollback.
