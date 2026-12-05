# EAM Work Order Monitor

A self-contained Docker Compose stack that exports EAM (Hexagon SmartCloud) work orders and assets to XLSX, driven by Playwright against a headful Chromium container that holds a persistent signed-in EAM session.

```text
┌──────────────┐   CDP :9223    ┌──────────────┐   HTTP :8765   ┌──────────────┐
│   chromium   │◄───────────────│  eam-server  │◄───────────────│   monitor    │
│              │                │              │                │              │
│ holds the    │                │ drives Chrome │                │ static web   │
│ EAM session  │                │ writes XLSX  │                │ UI           │
└──────────────┘                └──────────────┘                └──────────────┘
     volume:                        volume:                          port 8080
   chrome-profile                  export-data
```

- **chromium** — Chrome with remote debugging; holds the signed-in EAM session in a persistent profile volume.
- **eam-server** — Python HTTP API (`:8765`) that drives Chrome over CDP, runs Playwright exports, and serves the finished XLSX.
- **monitor** — Static web UI (`:8080`) with an embedded noVNC console for signing in to EAM, plus export controls and a new **Playwright recording system**.

## Features

- **One-click export** — Click **Run Playwright Export & Download XLSX** in the Import & Data panel; the file is downloaded and imported into the monitor automatically.
- **Embedded remote console** — Sign in to EAM through a noVNC console served same-origin from the monitor under `/novnc/`; no CORS or frame-header work-arounds.
- **Session reuse** — The EAM session lives in the Chromium container's profile volume, so you normally sign in once. Cancel Connection clears cookies and closes EAM/SSO tabs without killing the browser.
- **Automatic session recovery** — Set `EAM_USERNAME`/`EAM_PASSWORD` in `.env` and the exporter re-signs in after the SSO session expires.
- **TST / PRD** — Switch environments from a dropdown in the monitor; no restart required.
- **Playwright recording system (new)** — Record browser interactions as named steps, save them as JSON, and replay them later via custom buttons in the monitor UI. No code required.

## Quick start

```bash
git clone <your-repo> workOrder
cd workOrder
cp .env.example .env          # optional - defaults work out of the box
docker compose up -d --build
```

Open the monitor:

```
http://<host>:8080/
```

Then:

1. Go to **Import & Data**.
2. Click **Connect to EAM** — the embedded Remote Browser Console expands in the page.
3. Sign in with your Microsoft credentials inside the console.
4. Click **Run Playwright Export & Download XLSX**.

## Configuration

All settings live in `.env` (copy `.env.example` to get started). `.env` is git-ignored — never commit credentials.

| Variable | Default | Purpose |
|---|---|---|
| `MONITOR_PORT` | `8080` | Host port for the web UI |
| `EAM_SERVER_PORT` | `8765` | Host port for the export API |
| `CDP_PORT` | `9222` | Host port for Chrome's DevTools (via the CDP proxy) |
| `NOVNC_PORT` | `6080` | Host port for the noVNC console (popup fallback only) |
| `EAM_ENVIRONMENT` | `TST` | `TST` or `PRD` |
| `EAM_TENANT` | `QVMKX1703101517_TST` | Tenant code on the login URL |
| `EAM_BASE_URL` | `https://se2.eam.hxgnsmartcloud.com` | EAM host |
| `EAM_USERNAME` / `EAM_PASSWORD` | *(empty)* | Optional SSO auto-recovery |
| `HEADLESS` | `0` | `1` = no display, no noVNC console |
| `VNC_PASSWORD` | *(empty)* | Password for the noVNC console |
| `SERVER_BASE` | *(empty)* | Public URL of the export server |
| `NOVNC_BASE` | *(empty)* | Public URL of the noVNC console |

## Playwright recording system (new)

The monitor now includes a **record / replay** system for EAM browser interactions. Use it to program what the export script should do — no Python required.

### Recording

1. Open the monitor → **Import & Data**.
2. Click **● Start Recording**. This creates a live recording session on the export server.
3. Perform the actions you want scripted (navigate, fill fields, click buttons, wait for pages). Each action is captured as a step.
4. Click **⏹ Stop Recording**. The recording is saved as JSON on the server.
5. Saved recordings appear under **Saved Recordings** with per-item **[Run]** and **[Delete]** buttons.

### Running a recording

Click **[Run]** next to any saved recording. It replays every step against the Chromium container (or your local Chrome via CDP) and returns success/failure per step.

### What gets recorded

| Step type | What it does |
|---|---|
| `navigate` | Go to a URL (SSO login is handled automatically if credentials are provided) |
| `fill` | Fill a field with a value |
| `click` | Click a button or link |
| `wait_for_selector` | Wait for an element to appear |
| `wait_for_url_contains` | Wait until the URL contains a substring |
| `wait_for_timeout` | Sleep for a fixed time |
| `wait_for_download` | Wait for a file download and save it |

Downloads triggered by clicks are captured and saved under the server's data directory. Credentials are never sent by the browser — they come from `EAM_USERNAME`/`EAM_PASSWORD` in `.env` or are passed at run time.

### Behind the scenes

- `browser_automation/recorder.py` — the recording engine (`RecorderEngine`)
- `browser_automation/eam_server.py` — 7 new API endpoints: `POST /record/start`, `POST /record/stop`, `POST /record/step`, `GET /recordings`, `GET /recordings/{id}`, `POST /recordings/{id}/run`, `DELETE /recordings/{id}`
- `work-order-monitor 22 1.html` — the custom buttons and recordings list in the UI

## Export server API

The exporter listens on `:8765` inside the `eam-server` container.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/status` | Exporter health and last-run information |
| `GET` | `/cdp-status` | Whether Chrome is reachable, plus `signedIn` and `sessionDetail` |
| `POST` | `/connect` | Navigate the browser to the EAM login page (`{"loginUrl": "..."}`) |
| `POST` | `/disconnect` | Close the EAM/SSO tabs and clear the EAM/SSO cookies |
| `POST` | `/export` | Run the Playwright export and write the XLSX (background, `202`) |
| `GET` | `/download` | Download the most recent export |
| `GET` | `/environments` | List TST/PRD configurations |
| `POST` | `/record/start` | Start a Playwright recording session |
| `POST` | `/record/stop` | Stop and save a recording |
| `POST` | `/record/step` | Append a step to a live recording |
| `GET` | `/recordings` | List saved recordings |
| `GET` | `/recordings/{id}` | Get a recording with all steps |
| `POST` | `/recordings/{id}/run` | Replay a recording |
| `DELETE` | `/recordings/{id}` | Delete a recording |

## Docker deployment

See [DOCKER.md](DOCKER.md) for the full deployment guide, configuration reference, rootless Docker notes, split-host deployments, and troubleshooting.

```bash
docker compose ps                 # status and health
docker compose logs -f eam-server # exporter logs
docker compose logs -f chromium   # browser logs
docker compose down               # stop (volumes are kept)
docker compose down -v            # stop and delete the session + exports
```

## Local development (without Docker)

The `browser_automation/` directory is a standalone Python utility:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r browser_automation/requirements.txt
python -m playwright install chromium
```

Run an export:

```bash
cd browser_automation
python eam_export.py --include-workorders --use-download --output workorders.xlsx
```

Run the local HTTP server for browser-triggered exports:

```bash
python eam_server.py --port 8765
```

Launch Playwright Codegen to map locators:

```bash
./launch_codegen.sh          # TST (default)
./launch_codegen.sh PRD      # Production
```

See [browser_automation/README.md](browser_automation/README.md) for details.

## Operations

**Reset the EAM session** (force a fresh sign-in):

```bash
docker compose down
docker volume rm workOrder_chrome-profile
docker compose up -d
```

**Cancel Connection** (end the session without touching the browser):

```bash
curl -X POST http://<host>:8765/disconnect
```

**Reconnect** (point the browser at the EAM login page):

```bash
curl -X POST http://<host>:8765/connect \
  -H "Content-Type: application/json" \
  -d '{"loginUrl":"https://se2.eam.hxgnsmartcloud.com/web/base/logindisp?tenant=QVMKX1703101517_TST"}'
```

## Security notes

- The noVNC console gives full control of the container's browser to anyone who can reach it. Set `VNC_PASSWORD` and keep the ports on a trusted network, or tunnel them over SSH.
- `.env` is git-ignored. Do not commit credentials.
- The export API has no authentication. Keep port `8765` on a trusted network or behind a reverse proxy.

## Project structure

```
workOrder/
├── README.md                      # this file
├── DOCKER.md                      # full Docker deployment guide
├── .env.example                   # configuration template (copy to .env)
├── docker-compose.yml             # three-service Compose stack
├── Dockerfile                     # eam-server + monitor image
├── docker/
│   ├── Dockerfile.chromium        # Chrome + CDP proxy + noVNC image
│   ├── cdp-proxy.py               # republishes Chrome DevTools on 0.0.0.0
│   ├── chrome-entrypoint.sh       # Chromium container entrypoint
│   └── entrypoint-monitor.sh      # monitor container entrypoint
├── browser_automation/            # Playwright export tooling
│   ├── eam_export.py              # EAM exporter (Playwright)
│   ├── eam_server.py              # export HTTP API (+ recording endpoints)
│   ├── recorder.py                # Playwright record/replay engine
│   ├── eam_locators.py            # EAM selectors (TST / PRD)
│   ├── map_page.py                # Playwright Codegen launcher
│   ├── scrape.py                  # generic page scraper
│   ├── launch_codegen.sh          # Codegen launch helper
│   └── requirements.txt
├── work-order-monitor 22 1.html   # monitor web UI (record buttons + console)
├── n8n/                           # n8n workflow definitions
├── tests/                         # tests
└── *.xlsx                         # sample / test export files
```

---

*Built for the EAM Work Order Monitor. Exports work orders and assets from Hexagon EAM SmartCloud (TST / PRD) to XLSX via Playwright and Chromium.*