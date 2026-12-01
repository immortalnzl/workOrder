#!/bin/sh
# =============================================================================
# Serve the Work Order Monitor and generate its runtime config.
# =============================================================================
# The monitor is a single static HTML file.  It needs to know where the EAM
# export server lives; that address differs between a laptop and a home
# server, so it is injected here at start-up instead of being hard-coded.
# =============================================================================
set -eu

MONITOR_DIR="${MONITOR_DIR:-/app/monitor}"
MONITOR_PORT="${MONITOR_PORT:-8080}"
# Public address of the export server as seen from the user's browser.
# Leave empty to derive it from the browser's own host (same host, port 8765).
SERVER_BASE="${SERVER_BASE:-}"
SERVER_PORT="${SERVER_PORT:-8765}"
# Public address of the noVNC console that shows the container's browser.
# Leave empty to derive it from the browser's own host (same host, port 6080).
NOVNC_BASE="${NOVNC_BASE:-}"
NOVNC_PORT="${NOVNC_PORT:-6080}"

cat > "$MONITOR_DIR/config.js" <<EOF
/* Generated at container start-up - do not edit by hand. */
window.WOM_CONFIG = {
  serverBase: "${SERVER_BASE}",
  serverPort: ${SERVER_PORT},
  novncBase: "${NOVNC_BASE}",
  novncPort: ${NOVNC_PORT}
};
EOF

echo "Monitor config: serverBase='${SERVER_BASE}' serverPort=${SERVER_PORT} novncBase='${NOVNC_BASE}' novncPort=${NOVNC_PORT}"

cd "$MONITOR_DIR"
exec python -m http.server "$MONITOR_PORT" --bind 0.0.0.0
