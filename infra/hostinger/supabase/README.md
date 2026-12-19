# TEF private Supabase deployment

Phase 4 runs independently of OpenShip on the Hostinger VPS. These files
are the private deployment overlay for the [official Docker distribution](https://github.com/supabase/supabase/tree/226c4aab90ab2ecf2841271bec666440c94b325b/docker).
They do not change the developer stack in `infra/compose`.

## Operating the installation

Run these commands as the dedicated administrator in `~/tef-supabase`.
Use only the TEF Compose file in this directory. The upstream reset scripts
can destroy database and media volumes. Avoid printing resolved Compose
configuration, container environments or signed URLs.

```sh
docker compose --profile studio config --quiet
docker compose up -d --wait --wait-timeout 150
python3 verify.py
```

The default stack has an isolated network. Only Nginx publishes a port,
on VPS loopback. Its API listener accepts Auth and Storage paths. PostgREST
stays internal. The SSH tunnel below forwards the private API to the Mac.
Use the public certificate in `tls/public.crt` fetched over authenticated SSH
for client verification. The initial certificate expires March 18, 2027 UTC.

```sh
ssh -N -o ExitOnForwardFailure=yes -o IdentitiesOnly=yes -i ~/.ssh/tef-openship \
  -L 127.0.0.1:18444:127.0.0.1:18444 tefadmin@srv2288242.hstgr.cloud
```

Start the optional Studio profile only for administration. It also enables
Postgres Meta and a separate proxy to the full gateway. Forward loopback
port 18445 through SSH in the same way, using Studio's generated credentials.
Close the tunnel and stop these three services when done.

```sh
docker compose --profile studio up -d --wait admin meta studio
# After using Studio
docker compose --profile studio stop admin studio meta
python3 verify.py
```

## Provisioning a separate empty installation

1. Use a new directory with mode 0700. Extract the pinned upstream `docker/`
   tree there, including the SQL and Envoy bind mounts. Keep the upstream
   files readable inside the containers. Use Docker Compose, OpenSSL, jq
   and Python 3. Never run key generation against an existing installation.
2. With `umask 077`, copy the upstream `.env.example` to `.env`. Run
   `sh utils/generate-keys.sh --update-env >/dev/null` followed by
   `sh utils/add-new-auth-keys.sh --update-env >/dev/null` in the upstream
   directory. Both scripts can print credentials. Protect the generated
   environment and retire the intermediate `.env.old` after verifying the new keys.
3. Install this directory's Compose file over the upstream file, along with
   the two Nginx configs and `verify.py`. Set the following non-secret values
   in the generated environment, preserving all generated keys. Leave SMTP
   user, password, extra redirects and Studio's OpenAI key empty.
4. Provision a private TLS certificate and key in `tls/public.crt` and
   `tls/private.key`, with 127.0.0.1 in the certificate SAN. Restrict the key
   and `.env` to mode 0600. Use the operating checks above. Before restoring
   real backups, recover the original keys and volume configuration instead
   of generating replacements.

```dotenv
COMPOSE_FILE=docker-compose.yml
SUPABASE_PUBLIC_URL=https://127.0.0.1:18444
API_EXTERNAL_URL=https://127.0.0.1:18444/auth/v1
SITE_URL=https://127.0.0.1:18443
ADDITIONAL_REDIRECT_URLS=
JWT_EXPIRY=900
DISABLE_SIGNUP=true
ENABLE_EMAIL_SIGNUP=true
ENABLE_EMAIL_AUTOCONFIRM=false
ENABLE_ANONYMOUS_USERS=false
ENABLE_PHONE_SIGNUP=false
ENABLE_PHONE_AUTOCONFIRM=false
SMTP_HOST=mailpit
SMTP_PORT=1025
SMTP_ADMIN_EMAIL=auth@tef.invalid
SMTP_SENDER_NAME=TEF
SMTP_USER=
SMTP_PASS=
DASHBOARD_USERNAME=tefadmin
STUDIO_DEFAULT_PROJECT=TEF
STUDIO_DEFAULT_ORGANIZATION=TEF
GLOBAL_S3_BUCKET=tef
STORAGE_TENANT_ID=tef
REGION=us-east-1
PGRST_DB_SCHEMAS=public
```

## Storage and recovery

The approved production exception to TEF's MinIO convention uses Supabase
Storage's file backend with the S3 protocol enabled. Back up the private
objects in `volumes/storage` consistently with PostgreSQL, including the
Storage catalog and Auth schema. Preserve the `tef-supabase_db-config`
volume, `.env`, TLS material and deployment files in encrypted recovery
storage. PostgreSQL's live data is in `volumes/db/data`. Use a consistent
database backup procedure. Copying the live directory can leave an
unusable backup. Mailpit is an ephemeral test inbox.

The upstream versions of PostgreSQL and Storage were replaced with pinned
17.12.0.010 and v1.112.9 images. Auth issues ES256 tokens. Review database
and Storage migrations before changing image digests. Realtime, image
transformation, Edge Functions, analytics and connection pooling are off.
The next phase must budget database connections across API and worker
processes, verify TEF JWT handling and restrict browser-facing routes.
The temporary site redirect reserves port 18443 for the future private
frontend. Keep the previous trial stopped. Replace private URLs and TLS
settings before public launch.

## Verification on December 18, 2026

On an empty installation, a synthetic account signed in and received a
recovery message in Mailpit. A 6,000-byte private S3 object matched both
S3 and signed HTTPS downloads before and after recreating all seven
containers. Anonymous and unprivileged downloads were denied. An ordinary
user received HTTP 403 from Auth administration. Studio returned 401
without credentials and 200 with them, then its listener closed after stop.
After cleanup, counts for users, sessions, objects and buckets were zero.
These checks cover container recreation. Host reboot, production workload,
Cloud restore and public TLS tests remain pending.
