# Docker Deployment

The Work Order Monitor runs as a self-contained Docker Compose stack. It needs
nothing from the host except Docker and Docker Compose — no Python, no
Playwright, no Chrome.

```
┌──────────────┐   CDP :9223    ┌──────────────┐   HTTP :8765   ┌──────────────┐
│   chromium   │◄───────────────│  eam-server  │◄───────────────│   monitor    │
│              │                │              │                │              │
│ holds the    │                │ drives Chrome │                │ static web   │
│ EAM session  │                │ writes XLSX  │                │ UI           │
└──────────────┘                └──────────────┘                └──────────────┘
     volume:                        volume:                          port 8080
  chrome-profile                  export-data
```

Chrome itself only listens on `127.0.0.1:9222` inside the container (Chrome
136+ removed the `--remote-debugging-address` switch), so a small proxy
republishes the endpoint on `0.0.0.0:9223`. That is the port the exporter
uses.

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

## Rootless Docker

The stack runs unchanged under rootless Docker (`dockerd-rootless.sh`, or
Docker Desktop's rootless mode). Nothing in the images needs privileges that
rootless forbids:

- The images never call `sudo` or `su`. The Playwright browser is installed
  with `playwright install chromium` (no `--with-deps`), because `--with-deps`
  shells out to `sudo`/`su` to install system packages and fails with exit
  code 127 when neither is available.
- All system libraries are installed explicitly with `apt-get` in the
  Dockerfile, so no privilege escalation is needed at build time.
- The Chromium container runs with `--no-sandbox`, which is required inside a
  user namespace and is already set in `docker/chrome-entrypoint.sh`.

Two things to be aware of:

- **Ports.** Rootless Docker publishes ports above 1024 directly. The stack
  uses 8080, 8765, 9222 and 6080, so no extra configuration is needed.
- **The CDP proxy is plain userspace.** It opens ordinary TCP sockets, so it
  needs no capabilities and works unchanged under rootless Docker.
- **Volumes.** Named volumes are stored under `~/.local/share/docker` rather
  than `/var/lib/docker`. The EAM session and the exported work orders are
  unaffected — they live in the `chrome-profile` and `export-data` volumes.

If you use `systemd` for the rootless daemon, make sure it is enabled so the
stack starts on boot:

```bash
systemctl --user enable --now docker
loginctl enable-linger "$USER"
```

## First-time sign-in to EAM

The EAM session lives **inside the Chromium container**, not in your own
browser. Sign in through the **embedded console** in the monitor:

1. Open the monitor at `http://<host>:8080/` and go to **Import & Data**.
2. Click **Connect to EAM** — it navigates the container's browser to the EAM
   login page and expands the **Remote Browser Console** panel right there in
   the page.
3. Sign in with your Microsoft credentials inside that console.
4. The console **stays live** while you use the rest of the monitor — switching
   views or collapsing the panel does not disconnect it (the VNC session
   auto-reconnects after a network blip).
5. Back in the monitor, click **Run Playwright Export & Download XLSX**.

If you prefer a detached window, click **🗗 Open in New Window** in the console
panel — that opens the classic noVNC page at `http://<host>:6080/vnc.html`.

The console is served same-origin from the monitor itself under `/novnc/`
(the monitor container reverse-proxies the noVNC server in the Chromium
container), so it can be embedded in an `<iframe>` without any CORS or
frame-header work-arounds. The bundled noVNC is version **1.3.0**, whose
`connect()` requires an explicit `host`/`port` and builds the WebSocket URL as
`ws://<host>:<port>/<path>` — the monitor therefore pins `host`, `port`,
`encrypt` and `path` in the console URL.

If `VNC_PASSWORD` is set, the password is prompted **inside the console** by
noVNC's own credentials dialog — it is never placed in a URL, `config.js`, or
any committed file.

The session persists in the `chrome-profile` volume, so you normally only sign
in once. To force a fresh sign-in:

The session persists in the `chrome-profile` volume, so you normally only sign
in once. To force a fresh sign-in:

```bash
docker compose down
docker volume rm workOrder_chrome-profile
docker compose up -d
```

### Cancelling the connection

The monitor's **Cancel Connection** button ends the EAM session without
touching the browser itself:

- every tab on the EAM host (and on the Microsoft sign-in host) is closed;
- the EAM cookies and the Microsoft SSO cookies are cleared, so the next
  sign-in really does ask for credentials again;
- the browser keeps running, so the `chrome-profile` volume and the rest of
  the container are untouched.

The status badge next to the buttons reflects the real state, polled from the
server every five seconds:

| Badge | Meaning |
| --- | --- |
| 🟢 Connected | EAM is signed in — a tab is open on the EAM host and is not the login page |
| 🟡 Browser ready | Chrome is up, but EAM is not signed in (no tab, on the login page, or a sign-in is in progress) |
| 🔴 Not connected | Chrome or the export server is unreachable |

**Cancel Connection** is offered whenever there is something to cancel — a
signed-in EAM tab or a sign-in that is still in progress. It is hidden when
the browser has no EAM tab at all.

The same thing can be done from the command line:

```bash
# End the session
curl -X POST http://<host>:8765/disconnect

# Point the browser back at the EAM login page
curl -X POST http://<host>:8765/connect \
  -H "Content-Type: application/json" \
  -d '{"loginUrl":"https://se2.eam.hxgnsmartcloud.com/web/base/logindisp?tenant=QVMKX1703101517_TST"}'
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
| `CDP_PORT` | `9222` | Host port for Chrome's debugging protocol (via the proxy) |
| `NOVNC_PORT` | `6080` | Host port for the noVNC console (popup fallback only — the embedded console is served from the monitor on `MONITOR_PORT` under `/novnc/`) |
| `NOVNC_UPSTREAM` | `chromium:6080` | Upstream address the monitor's `/novnc/` proxy forwards to |
| `NOVNC_PREFIX` | `/novnc` | URL prefix under which the monitor publishes the embedded console |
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

### Export server API

The exporter listens on `:8765` inside the `eam-server` container.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/status` | Exporter health and last-run information |
| `GET` | `/cdp-status` | Whether Chrome is reachable, plus `signedIn` and `sessionDetail` |
| `POST` | `/connect` | Navigate the browser to the EAM login page (`{"loginUrl": "..."}`) |
| `POST` | `/disconnect` | Close the EAM/SSO tabs and clear the EAM/SSO cookies |
| `POST` | `/export` | Run the Playwright export and write the XLSX |
| `GET` | `/download` | Download the most recent export |

`/connect` reuses an existing EAM, sign-in or blank tab when there is one, so
clicking **Connect to EAM** repeatedly does not pile up tabs.

## Troubleshooting

**Build fails with `exit code: 127`**
Exit 127 from the Playwright step means a binary could not start. Two causes
are covered by the current Dockerfiles:

- `error while loading shared libraries: libatomic.so.1` — the bundled
  Node.js driver needs `libatomic1`, `libgcc-s1` and `libstdc++6`, which the
  `python:3.12-slim-bookworm` base image does not ship. Both Dockerfiles
  install them explicitly.
- `sudo: not found` — caused by `playwright install --with-deps`, which tries
  to elevate privileges. The Dockerfiles use plain `playwright install
  chromium` instead.

If you built the images before this fix, rebuild them:

```bash
docker compose build --no-cache
```

**Build fails with `unexpected end of statement while looking for matching double-quote`**
This is a Dockerfile *parsing* error, not a runtime error. It happens when a
`COPY`/`ADD` source path contains spaces and is written in the shell form:

```dockerfile
COPY "work-order-monitor 22 1.html" /app/monitor/   # BROKEN
```

BuildKit splits the source on whitespace *before* it honours the quotes, so
the path is shredded into `"work-order-monitor`, `22` and `1.html"` and the
leftover quote is unbalanced. Use the JSON (exec) form instead — it is parsed
as a JSON array, so spaces are preserved:

```dockerfile
COPY ["work-order-monitor 22 1.html", "/app/monitor/index.html"]
```

The current `Dockerfile` already does this. If you hit this error, you are
building an older revision — pull and rebuild:

```bash
git pull && docker compose build --no-cache
```

**"CDP unreachable" / "Export server offline"**
The browser cannot reach the export server. Check `docker compose ps` and
confirm the monitor is served over HTTP (not opened as a `file://` URL). If
the two are on different hosts, set `SERVER_BASE`.

**`/cdp-status` reports `"reachable": false` with "Connection refused"**
The exporter cannot attach to Chrome. This is almost always the CDP proxy
missing or not running. Check it:

```bash
docker compose logs chromium | grep cdp-proxy
docker compose exec -T eam-server curl -sS http://chromium:9223/json/version
```

If the second command fails, the proxy is not up. The proxy is started by
`docker/chrome-entrypoint.sh`; if the image predates it, rebuild:

```bash
docker compose build --no-cache chromium && docker compose up -d
```

**Why is there a CDP proxy at all?**
Chrome 136 removed the `--remote-debugging-address` switch, so the DevTools
HTTP server always binds to `127.0.0.1` — inside the container that makes it
unreachable from the `eam-server` container. The proxy in `docker/cdp-proxy.py`
listens on `0.0.0.0:9223` and forwards to `127.0.0.1:9222`.

It also rewrites the `Host` header, because Chrome rejects requests whose
`Host` is a DNS name:

```
Host header is specified and is not an IP address or localhost.
```

The proxy replaces it with the container's own IP address, which Chrome
accepts — and which also makes the `webSocketDebuggerUrl` in `/json/version`
point somewhere the client can actually reach.

**"No EAM session and no credentials - sign in to EAM first"**
The Chromium container has no valid EAM session. Open the monitor's **Import & Data** view, click **Connect to EAM** (which expands the embedded console), and sign in there — or set `EAM_USERNAME`/`EAM_PASSWORD` in `.env`.

**The embedded console shows "Must set host" or does not connect**
The container ships noVNC **1.3.0**, whose `connect()` hard-requires a non-empty
`host` and has no relative-URL support. The monitor pins `host`/`port`/`encrypt`
and sets `path` to `<NOVNC_PREFIX>/websockify` in the console URL. If you see
this error, the monitor image predates that fix — rebuild:

```bash
docker compose build --no-cache monitor && docker compose up -d monitor
```

**The noVNC console is blank**
The virtual display did not start. Check `docker compose logs chromium`. If
the image was built before the noVNC support was added, rebuild it:

```bash
docker compose build --no-cache chromium
```

**The Chromium container restarts in a loop with "Missing X server or $DISPLAY"**
A previous container instance left a stale X socket behind at
`/tmp/.X11-unix/X99`. Xvfb refuses to start when the socket file already
exists, so the container never gets a display and keeps restarting. The
entrypoint now removes the stale socket and lock file before starting Xvfb
and waits for the display with `xdpyinfo` rather than just checking that the
socket file appeared. If your image predates that fix, rebuild it:

```bash
docker compose build --no-cache chromium && docker compose up -d chromium
```

**The browser disappears after closing the last tab**
Chrome quits when its last tab is closed, which would also destroy the
signed-in session. The entrypoint passes `--keep-alive-for-test` so Chrome
stays alive, and the disconnect endpoint opens a blank safety tab before it
closes the EAM tabs.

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

- The noVNC console (embedded at `http://<host>:8080/novnc/` or the popup at
  port 6080) gives full control of the container's browser to anyone who can
  reach the monitor. Set `VNC_PASSWORD` and keep the ports on a trusted
  network, or tunnel them over SSH:
  ```bash
  ssh -L 8080:localhost:8080 -L 6080:localhost:6080 user@host
  ```
- `.env` is git-ignored. Do not commit credentials.
- The export API has no authentication. Keep port `8765` on a trusted network
  or behind a reverse proxy.
