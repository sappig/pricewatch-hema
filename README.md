# HEMA Price Watcher

A lightweight, self-hosted FastAPI application that monitors HEMA product pages and sends ntfy push notifications and optional SMTP email alerts.

## Live scraping status

Stage 1 checked HEMA's public `robots.txt`: product paths are not disallowed. HEMA is a dynamic Demandware storefront; extraction prefers JSON-LD and embedded public product fields, with visible HTML fallbacks. Because live HEMA structure can change, verify a real product page in the container with the immediate-check button. JavaScript-only fields will require Playwright later or when JSON-LD is insufficient.

## Security and ntfy topics

The public dashboard is bound to `127.0.0.1` through Docker Compose. Add a reverse proxy/VPN for remote access. Public ntfy topics are readable by anyone who knows the topic name. Use a random, unguessable topic and configure ntfy server access controls for sensitive use.

Never commit `.env`. ntfy tokens and SMTP passwords are environment-only and are not displayed by the dashboard.

## Configure

```bash
cd /path/to/Hema-watch
cp .env.example .env
chmod 600 .env
nano .env
```

Set `NTFY_TOPIC` to a random topic, for example generated locally:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
```

## Debian / OMV commands

```bash
cd /path/to/Hema-watch
docker compose pull
docker compose up -d --build
docker compose ps
docker compose logs -f hema-price-watcher
```

Open `http://SERVER-IP:3554`. The compose file also binds locally to the OMV host; use `ssh -L 8080:127.0.0.1:8080 user@server-ip` and open `http://127.0.0.1:8080` if no direct LAN binding is desired.

## Deploy on OpenMediaVault from GHCR

Create a directory and `.env` on the OMV host:

```bash
mkdir -p /srv/dev-disk-by-label-docker/hema-watch
cd /srv/dev-disk-by-label-docker/hema-watch
wget -O docker-compose.omv.yml https://raw.githubusercontent.com/sappig/sappig/main/docker-compose.omv.yml
wget -O .env https://raw.githubusercontent.com/sappig/sappig/main/.env.example
chmod 600 .env
nano .env

docker compose -f docker-compose.omv.yml pull
docker compose -f docker-compose.omv.yml up -d
docker compose -f docker-compose.omv.yml logs -f
```

Open `http://OMV-IP:3554`. The OMV Compose file uses `ghcr.io/sappig/sappig:latest` and a persistent `hema_data` Docker volume.

For a private GHCR package, authenticate once on OMV:

```bash
echo 'YOUR_GITHUB_PAT' | docker login ghcr.io -u sappig --password-stdin
```

A GitHub PAT used only for pulling should have the `read:packages` scope.

## ntfy mobile setup

1. Install ntfy from the Android or iOS app store.
2. Subscribe to the exact `NTFY_TOPIC` configured in `.env`.
3. Set `NTFY_SERVER=https://ntfy.sh` or your authenticated self-hosted HTTPS server.
4. Set `NTFY_ENABLED=true` and restart:

```bash
docker compose up -d --build
docker compose restart
```

Use Dashboard → **Test ntfy** to send a real test message. Server acceptance means the ntfy server accepted the HTTP request; app delivery can only be confirmed in the app itself.

For authenticated ntfy, set `NTFY_TOKEN` to a bearer token. The token is never returned by API or dashboard output.

## Optional SMTP

Set `EMAIL_ENABLED=true`, SMTP host/port, credentials, sender and recipient. Port 587 uses STARTTLS. Port 465 uses implicit TLS.

## Data and operations

SQLite and WAL mode are stored in the `hema_data` Docker volume. Update with:

```bash
git pull
docker compose up -d --build
docker image prune -f
```

Remove only when intentionally deleting history:

```bash
docker compose down
docker volume rm Hema-watch_hema_data
```

Volume name may vary; inspect `docker volume ls` first.

## Tests

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q
```

## Important Note for OMV Users

When deploying on OpenMediaVault (OMV), ensure that you are using the prebuilt image from `ghcr.io/sappig/sappig:latest`. Do not attempt to build the image from the Dockerfile, as this is not supported and may result in a non-functional setup. Always pull the latest image and follow the deployment instructions carefully.

The container entrypoint repairs ownership of the named `/data` volume automatically for UID `1000` and GID `100` before starting. The app does not run as root.

On OMV, after updating the Compose file:

```bash
cd /srv/dev-disk-by-label-docker/hema-watch
docker compose pull
docker compose up -d --force-recreate --no-build
docker compose logs -f hema-price-watcher
```
