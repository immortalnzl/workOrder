#!/bin/sh
# =============================================================================
# Start Chromium with the DevTools Protocol enabled, plus a virtual display
# and a noVNC bridge so the browser can be driven remotely.
# =============================================================================
# The exporter connects over CDP, so the browser must:
#   * listen on a fixed port (9222 by default)
#   * use a persistent profile directory (so the EAM SSO session survives)
#   * not exit when the last tab is closed
#
# The profile lives on a Docker volume, so cookies persist across restarts.
#
# The EAM sign-in happens inside THIS browser, not in the user's own browser.
# To make that possible the container runs:
#
#   Xvfb        virtual framebuffer (:99)
#   x11vnc      exports the framebuffer over VNC (5900)
#   websockify  serves noVNC over HTTP/WebSocket (6080)
#
# so the user can sign in at http://<host>:6080/vnc.html
#
# Set HEADLESS=1 to skip the display stack entirely (useful when
# EAM_USERNAME/EAM_PASSWORD are set and the session can recover itself).
# =============================================================================
set -eu

CDP_PORT="${CDP_PORT:-9222}"
CDP_PROXY_PORT="${CDP_PROXY_PORT:-9223}"
CHROME_PROFILE="${CHROME_PROFILE:-/chrome-profile}"
DISPLAY="${DISPLAY:-:99}"
VNC_PORT="${VNC_PORT:-5900}"
NOVNC_PORT="${NOVNC_PORT:-6080}"
HEADLESS="${HEADLESS:-0}"
VNC_PASSWORD="${VNC_PASSWORD:-}"
# Page to open on start-up.  Pointing this at the EAM login URL means the
# noVNC console shows the sign-in form straight away instead of a blank tab.
EAM_LOGIN_URL="${EAM_LOGIN_URL:-}"

mkdir -p "$CHROME_PROFILE"

# Playwright installs Chromium under PLAYWRIGHT_BROWSERS_PATH.  The layout
# changed in Playwright 1.49: the binary now lives in "chrome-linux64" rather
# than "chrome-linux", so both are tried here.  Fall back to a system Chrome
# if the Playwright build is not present.
CHROME_BIN=""
for candidate in \
    "${PLAYWRIGHT_BROWSERS_PATH:-/ms-playwright}/chromium-*/chrome-linux64/chrome" \
    "${PLAYWRIGHT_BROWSERS_PATH:-/ms-playwright}/chromium-*/chrome-linux/chrome" \
    "${PLAYWRIGHT_BROWSERS_PATH:-/ms-playwright}/chromium_headless_shell-*/chrome-linux64/headless_shell" \
    /usr/bin/chromium \
    /usr/bin/chromium-browser \
    /usr/bin/google-chrome
do
    # shellcheck disable=SC2086
    found=$(ls -1 $candidate 2>/dev/null | head -n 1 || true)
    if [ -n "$found" ]; then
        CHROME_BIN="$found"
        break
    fi
done

if [ -z "$CHROME_BIN" ]; then
    echo "ERROR: no Chromium binary found." >&2
    echo "       Looked under ${PLAYWRIGHT_BROWSERS_PATH:-/ms-playwright} and in /usr/bin." >&2
    exit 1
fi

# -----------------------------------------------------------------------------
# Background helpers
# -----------------------------------------------------------------------------
PIDS=""

cleanup() {
    for pid in $PIDS; do
        kill "$pid" 2>/dev/null || true
    done
}
trap cleanup EXIT INT TERM

if [ "$HEADLESS" = "1" ]; then
    echo "HEADLESS=1 - starting Chromium without a display or noVNC bridge."
else
    if ! command -v Xvfb >/dev/null 2>&1; then
        echo "ERROR: Xvfb is not installed; cannot start the remote browser." >&2
        echo "       Rebuild the image, or set HEADLESS=1." >&2
        exit 1
    fi

    echo "Starting virtual display $DISPLAY (1920x1080x24)"
    # A container restart can leave a stale X socket behind.  Xvfb refuses to
    # start when the socket file already exists, so clear it first - otherwise
    # the display never comes up and Chrome dies with "Missing X server".
    rm -f "/tmp/.X11-unix/X${DISPLAY#:}" "/tmp/.X${DISPLAY#:}-lock" 2>/dev/null || true
    Xvfb "$DISPLAY" -screen 0 1920x1080x24 -nolisten tcp &
    PIDS="$PIDS $!"

    # Wait for the X server to accept connections.  The socket file appearing
    # is not enough - Xvfb creates it slightly before it can serve requests,
    # so probe the display itself until it answers.
    i=0
    while ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; do
        i=$((i + 1))
        if [ "$i" -gt 100 ]; then
            echo "ERROR: virtual display did not come up." >&2
            exit 1
        fi
        sleep 0.2
    done

    # VNC password file (optional).  Using -rfbauth keeps the password out of
    # the process list.
    VNC_ARGS="-display $DISPLAY -forever -shared -rfbport $VNC_PORT -noxdamage -repeat"
    if [ -n "$VNC_PASSWORD" ]; then
        PASSFILE=/tmp/vnc.pass
        x11vnc -storepasswd "$VNC_PASSWORD" "$PASSFILE" >/dev/null 2>&1
        VNC_ARGS="$VNC_ARGS -rfbauth $PASSFILE"
        echo "VNC password enabled."
    else
        VNC_ARGS="$VNC_ARGS -nopw"
        echo "WARNING: noVNC is running without a password. Set VNC_PASSWORD in .env."
    fi

    echo "Starting x11vnc on :$VNC_PORT"
    # shellcheck disable=SC2086
    x11vnc $VNC_ARGS -quiet &
    PIDS="$PIDS $!"

    if command -v websockify >/dev/null 2>&1; then
        NOVNC_WEB=""
        for dir in /usr/share/novnc /usr/share/webapps/novnc /opt/novnc; do
            if [ -f "$dir/vnc.html" ]; then
                NOVNC_WEB="$dir"
                break
            fi
        done
        if [ -n "$NOVNC_WEB" ]; then
            echo "Starting noVNC on :$NOVNC_PORT (web root $NOVNC_WEB)"
            websockify --web="$NOVNC_WEB" "$NOVNC_PORT" "localhost:$VNC_PORT" &
            PIDS="$PIDS $!"
        else
            echo "WARNING: noVNC web assets not found; skipping the noVNC bridge."
        fi
    else
        echo "WARNING: websockify is not installed; skipping the noVNC bridge."
    fi
fi

echo "Starting Chromium: $CHROME_BIN (CDP on :$CDP_PORT, profile $CHROME_PROFILE)"

# NOTE: there is deliberately no `--remote-debugging-address` switch here.
# Chrome 136+ removed it, so the DevTools server always binds to the loopback
# interface and cannot be reached from another container.  The proxy started
# below republishes the endpoint on all interfaces instead.
CHROME_ARGS="
    --remote-debugging-port=$CDP_PORT
    --user-data-dir=$CHROME_PROFILE
    --no-first-run
    --no-default-browser-check
    --disable-dev-shm-usage
    --disable-gpu
    --no-sandbox
    --disable-setuid-sandbox
    --disable-features=Translate,MediaRouter
    --disable-background-networking
    --disable-sync
    --metrics-recording-only
    --mute-audio
    --window-size=1920,1080
    --keep-alive-for-test
"

# Republish Chrome's loopback-only DevTools endpoint on all interfaces so the
# `eam-server` container can attach to it.  The proxy also rewrites the Host
# header, because Chrome rejects requests whose Host is a DNS name.
echo "Starting CDP proxy on :$CDP_PROXY_PORT -> 127.0.0.1:$CDP_PORT"
python3 /usr/local/bin/cdp-proxy.py \
    --listen-host 0.0.0.0 \
    --listen-port "$CDP_PROXY_PORT" \
    --target-host 127.0.0.1 \
    --target-port "$CDP_PORT" &
PIDS="$PIDS $!"

if [ "$HEADLESS" = "1" ]; then
    CHROME_ARGS="$CHROME_ARGS --headless=new"
else
    CHROME_ARGS="$CHROME_ARGS --disable-infobars --start-maximized"
fi

START_URL="about:blank"
if [ -n "$EAM_LOGIN_URL" ]; then
    START_URL="$EAM_LOGIN_URL"
    echo "Opening EAM login page: $START_URL"
fi

# shellcheck disable=SC2086
exec "$CHROME_BIN" $CHROME_ARGS "$START_URL"
