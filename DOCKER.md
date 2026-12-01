# Docker Deployment

The Work Order Monitor runs as a self-contained Docker Compose stack. It needs
nothing from the host except Docker and Docker Compose — no Python, no
Playwright, no Chrome.

```
┌──────────────┐   CDP :9222    ┌──────────────┐   HTTP :8765   ┌──────────────┐
│   chromium   │◄───────────────│  eam-server  │◄───────────────│   monitor    │
│              │                │              │                │              │
│ holds the    │                │ drives Chrome │                │ static web   │
│ EAM session  │                │ writes XLSX  │                │ UI           │
└──────────────┘                └──────────────┘                └──────────────┘
     volume:                        volume:                          port 8080
  chrome-profile                  export-data
```

## Quick start

```bash
git clone <your-repo> workOrder
cd workOrder
cp .env.example .env          # optional - defaults work out of the box
docker compose up -d --build
```

Then open the monitor:

```
http://<host>:8080/
```

## First-time sign-in to EAM

The EAM session lives **inside the Chromium container**, not in your own
browser. Sign in through the noVNC console:

```
http://<host>:6080/vnc.html
```

Or click **Connect to EAM** in the monitor — it opens the same console.

1. Open the console and sign in with your Microsoft credentials.
2. Leave the console open (or just leave the container running — the session
   is stored in the `chrome-profile` volume and survives restarts).
3. Back in the monitor, click **Run Playwright Export & Download XLSX**.

The session persists in the `chrome-profile` volume, so you normally only sign
in once. To force a fresh sign-in:

```bash
docker compose down
docker volume rm workOrder_chrome-profile
docker compose up -d
```

### Automatic session recovery

If the EAM session expires, the exporter can sign in again on its own. Set
credentials in `.env`:

```dotenv
EAM_USERNAME=your.email@example.com
EAM_PASSWORD=...
```

Prefer a dedicated service account over your personal login. With credentials
set you can also run Chromium without a display:

```dotenv
HEADLESS=1
```

## Configuration

All settings live in `.env` (copy `.env.example` to get started).

| Variable | Default | Purpose |
| --- | --- | --- |
| `MONITOR_PORT` | `8080` | Host port for the web UI |
| `EAM_SERVER_PORT` | `8765` | Host port for the export API |
| `CDP_PORT` | `9222` | Host port for Chrome's debugging protocol |
| `NOVNC_PORT` | `6080` | Host port for the noVNC console |
| `EAM_ENVIRONMENT` | `TST` | `TST` or `PRD` |
| `EAM_TENANT` | `QVMKX1703101517_TST` | Tenant code on the login URL |
| `EAM_BASE_URL` | `https://se2.eam.hxgnsmartcloud.com` | EAM host |
| `EAM_USERNAME` / `EAM_PASSWORD` | *(empty)* | Optional SSO auto-recovery |
| `HEADLESS` | `0` | `1` = no display, no noVNC console |
| `VNC_PASSWORD` | *(empty)* | Password for the noVNC console |
| `SERVER_BASE` | *(empty)* | Public URL of the export server |
| `NOVNC_BASE` | *(empty)* | Public URL of the noVNC console |

### Split-host deployments

By default the monitor derives the export server's address from its own
location (`http://<same-host>:8765`), which is correct when everything runs on
one machine. If you publish the services on different hostnames, set them
explicitly:

```dotenv
SERVER_BASE=http://eam-server.home.arpa:8765
NOVNC_BASE=http://eam-server.home.arpa:6080
```

### Using a Chrome on the host instead of the container

To drive a Chrome that already runs on the host (for example one you are
already signed into), disable the `chromium` service and point the exporter at
it:

```bash
docker compose up -d eam-server monitor
```

with `CDP_ENDPOINT` set to the host's address:

```dotenv
CDP_ENDPOINT=http://host.docker.internal:9222
```

On Linux, `host.docker.internal` needs an extra mapping in
`docker-compose.yml`:

```yaml
services:
  eam-server:
    extra_hosts:
      - "host.docker.internal:host-gateway"
```

## Switching between TST and PRD

The host is the same for both environments; only the tenant code differs. Use
the **TST / PRD** dropdown in the monitor's EAM panel. The exporter resolves
the tenant from the request, so no restart is needed.

PRD exposes many more grid columns than TST. The exporter preserves unknown
columns rather than dropping them, so a PRD export carries the extra fields.

## Operations

```bash
docker compose ps                 # status and health
docker compose logs -f eam-server # exporter logs
docker compose logs -f chromium   # browser logs
docker compose restart eam-server # restart just the exporter
docker compose down               # stop (volumes are kept)
docker compose down -v            # stop and delete the session + exports
```

Exports are written to the `export-data` volume and served from
`http://<host>:8765/download` after a successful run.

## Troubleshooting

**"CDP unreachable" / "Export server offline"**
The browser cannot reach the export server. Check `docker compose ps` and
confirm the monitor is served over HTTP (not opened as a `file://` URL). If
the two are on different hosts, set `SERVER_BASE`.

**"No EAM session and no credentials - sign in to EAM first"**
The Chromium container has no valid EAM session. Open the noVNC console and
sign in, or set `EAM_USERNAME`/`EAM_PASSWORD` in `.env`.

**The noVNC console is blank**
The virtual display did not start. Check `docker compose logs chromium`. If
the image was built before the noVNC support was added, rebuild it:

```bash
docker compose build --no-cache chromium
```

**Port already in use**
Change the host-side port in `.env` (e.g. `MONITOR_PORT=8081`). The container
ports stay the same.

**The export times out**
The EAM shell holds long-lived connections, so the exporter deliberately does
not wait for network idle. Large exports (tens of thousands of work orders)
take several minutes. Watch `docker compose logs -f eam-server` for progress.

**Reset the EAM session**
See [First-time sign-in](#first-time-sign-in-to-eam) — deleting the
`chrome-profile` volume forces a fresh sign-in.

## Security notes

- The noVNC console gives full control of the container's browser to anyone
  who can reach the port. Set `VNC_PASSWORD` and keep the port on a trusted
  network, or tunnel it over SSH:
  ```bash
  ssh -L 6080:localhost:6080 user@host
  ```
- `.env` is git-ignored. Do not commit credentials.
- The export API has no authentication. Keep port `8765` on a trusted network
  or behind a reverse proxy.
