# HEMA Price Watcher

A lightweight, self-hosted FastAPI application that monitors HEMA product pages and sends ntfy push notifications and optional SMTP email alerts.

## Live scraping status

HEMA's public `robots.txt` permits normal public product-page access. The scraper prefers JSON-LD and embedded public product fields, with HTML fallbacks. Live HEMA page structure can change and is monitored through fixture and live-product tests.

## Security and ntfy topics

The public dashboard is bound to port `3554` through Docker Compose. Add a reverse proxy or VPN for remote access. Public ntfy topics are readable by anyone who knows the topic name. Use a random topic and configure ntfy server access controls where necessary.

Never commit `.env`. ntfy tokens and SMTP passwords are environment-only and are not displayed by the dashboard.

## Configure

```bash
cd /path/to/pricewatch-hema
cp .env.example .env
chmod 600 .env
nano .env
```

Set `NTFY_TOPIC` to a random topic:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
```

## Local development

```bash
cd /path/to/pricewatch-hema
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 3554
```

Windows:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 3554
```

## Deploy on OpenMediaVault from GHCR

Create a directory and `.env` on the OMV host:

```bash
mkdir -p /srv/dev-disk-by-label-docker/pricewatch-hema
cd /srv/dev-disk-by-label-docker/pricewatch-hema
wget -O docker-compose.yml https://raw.githubusercontent.com/sappig/pricewatch-hema/main/docker-compose.omv.yml
wget -O .env https://raw.githubusercontent.com/sappig/pricewatch-hema/main/.env.example
chmod 600 .env
nano .env

docker compose pull
docker compose up -d --force-recreate --no-build
docker compose logs -f hema-price-watcher
```

Open `http://OMV-IP:3554`. The OMV Compose file uses `ghcr.io/sappig/pricewatch-hema:amd64` and a persistent bind-mounted or named-volume `/data` location.

For private GHCR access:

```bash
echo 'YOUR_GITHUB_PAT' | docker login ghcr.io -u sappig --password-stdin
```

A GitHub PAT used only for pulling should have the `read:packages` scope.

## ntfy mobile setup

1. Install ntfy from the Android or iOS app store.
2. Subscribe to the exact `NTFY_TOPIC` configured in `.env`.
3. Set `NTFY_SERVER=https://ntfy.sh` or an authenticated self-hosted HTTPS server.
4. Set `NTFY_ENABLED=true` and recreate the container.

Use Dashboard → **Test ntfy** to send a real test message. Server acceptance means ntfy accepted the HTTP request; app delivery must be confirmed in the app.

## Optional SMTP

Set `EMAIL_ENABLED=true`, SMTP host/port, credentials, sender and recipient. Port 587 uses STARTTLS. Port 465 uses implicit TLS.

## Persistent data

For the supplied OMV bind-mount Compose configuration, ensure the host directory is writable by UID `1000` and GID `100`:

```bash
sudo mkdir -p /srv/dev-disk-by-uuid-3d2a95e2-00dc-457b-956f-a6914dc44a9e/SSD/Hema
sudo chown -R 1000:100 /srv/dev-disk-by-uuid-3d2a95e2-00dc-457b-956f-a6914dc44a9e/SSD/Hema
sudo chmod -R 2775 /srv/dev-disk-by-uuid-3d2a95e2-00dc-457b-956f-a6914dc44a9e/SSD/Hema
```

The application persists SQLite, WAL files, and history in `/data/hema.db`.

## Updating

```bash
cd /path/to/pricewatch-hema
git pull
docker compose pull
docker compose up -d --force-recreate --no-build
docker image prune -f
```

## Tests

```bash
python -m pytest -q
```
