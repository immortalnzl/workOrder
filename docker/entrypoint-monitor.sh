#!/bin/sh
# =============================================================================
# Serve the Work Order Monitor and generate its runtime config.
# =============================================================================
# The monitor is a single static HTML file.  It needs to know where the EAM
# export server lives; that address differs between a laptop and a home
# server, so it is injected here at start-up instead of being hard-coded.
#
# The monitor also embeds the container's noVNC console so the EAM sign-in
# happens without leaving the page.  The console is published under
# NOVNC_PREFIX on the monitor's own origin and forwarded to the noVNC
# upstream by monitor-server.py.
# =============================================================================
set -eu

MONITOR_DIR="${MONITOR_DIR:-/app/monitor}"
MONITOR_PORT="${MONITOR_PORT:-8080}"
# Loopback port used internally by monitor-server.py for the static files.
MONITOR_INTERNAL_PORT="${MONITOR_INTERNAL_PORT:-8081}"
# Public address of the export server as seen from the user's browser.
# Leave empty to derive it from the browser's own host (same host, port 8765).
SERVER_BASE="${SERVER_BASE:-}"
SERVER_PORT="${SERVER_PORT:-8765}"
# Public address of the noVNC console that shows the container's browser.
# Leave empty to derive it from the browser's own host (same host, port 6080).
NOVNC_BASE="${NOVNC_BASE:-}"
NOVNC_PORT="${NOVNC_PORT:-6080}"
# Where the embedded console is published on the monitor's own origin.
# Set to an empty string to disable the embedded console entirely.
NOVNC_PREFIX="${NOVNC_PREFIX-/novnc}"
# The noVNC/websockify server inside the Chromium container.
NOVNC_UPSTREAM="${NOVNC_UPSTREAM:-chromium:6080}"

cat > "$MONITOR_DIR/config.js" <<EOF
/* Generated at container start-up - do not edit by hand. */
window.WOM_CONFIG = {
  serverBase: "${SERVER_BASE}",
  serverPort: ${SERVER_PORT},
  novncBase: "${NOVNC_BASE}",
  novncPort: ${NOVNC_PORT},
  novncPath: "${NOVNC_PREFIX}"
};
EOF

echo "Monitor config: serverBase='${SERVER_BASE}' serverPort=${SERVER_PORT} novncBase='${NOVNC_BASE}' novncPort=${NOVNC_PORT} novncPath='${NOVNC_PREFIX}'"

cd "$MONITOR_DIR"
exec python /app/docker/monitor-server.py \
  --port "$MONITOR_PORT" \
  --internal-port "$MONITOR_INTERNAL_PORT" \
  --dir "$MONITOR_DIR" \
  --novnc-upstream "$NOVNC_UPSTREAM" \
  --novnc-prefix "$NOVNC_PREFIX"
