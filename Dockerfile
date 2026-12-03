# =============================================================================
# EAM Work Order Monitor - container image
# =============================================================================
# One image serves two roles, selected by the command in docker-compose.yml:
#
#   eam-server  -> python eam_server.py   (HTTP API on :8765)
#   monitor     -> static file server     (HTTP on :8080)
#
# Chromium is installed in the same image so the exporter can drive a real
# browser.  In Compose the browser runs as its own container (see
# docker-compose.yml) so the signed-in EAM session survives between exports.
# =============================================================================

FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    EAM_BASE_URL=https://se2.eam.hxgnsmartcloud.com \
    EAM_ENVIRONMENT=TST \
    EAM_TENANT=QVMKX1703101517_TST \
    CDP_ENDPOINT=http://chromium:9222 \
    EXPORT_DIR=/data

# --- System packages ---------------------------------------------------------
# Chromium + the fonts/libraries it needs, plus curl for the healthcheck.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        ca-certificates \
        fonts-liberation \
        fonts-noto-color-emoji \
        fonts-noto-cjk \
        fonts-unifont \
        fonts-freefont-ttf \
        fonts-ipafont-gothic \
        fonts-wqy-zenhei \
        fonts-tlwg-loma-otf \
        xfonts-scalable \
        libfontconfig1 \
        libfreetype6 \
        libasound2 \
        libatk-bridge2.0-0 \
        libatk1.0-0 \
        libatspi2.0-0 \
        libatomic1 \
        libcairo2 \
        libcups2 \
        libdbus-1-3 \
        libdrm2 \
        libgbm1 \
        libgcc-s1 \
        libglib2.0-0 \
        libnspr4 \
        libnss3 \
        libpango-1.0-0 \
        libstdc++6 \
        libx11-6 \
        libxcb1 \
        libxcomposite1 \
        libxdamage1 \
        libxext6 \
        libxfixes3 \
        libxkbcommon0 \
        libxrandr2 \
        libxrender1 \
        xdg-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# --- Python dependencies -----------------------------------------------------
COPY browser_automation/requirements.txt /app/browser_automation/requirements.txt
RUN pip install --no-cache-dir -r /app/browser_automation/requirements.txt

# --- Playwright browser ------------------------------------------------------
# Install the Chromium build that matches the Playwright Python package.
#
# NOTE: do NOT use `playwright install --with-deps` here.  That flag shells
# out to `sudo`/`su` to install system packages, which fails with exit code
# 127 ("command not found") on slim images and under rootless Docker.  The
# system libraries Chromium needs are installed explicitly in the apt step
# above, so the plain `install chromium` is all that is required.
#
# The `libatomic1` / `libgcc-s1` / `libstdc++6` packages above are what the
# bundled Node.js driver links against.  Without them the driver fails to
# start with "error while loading shared libraries: libatomic.so.1", which
# also surfaces as exit code 127.
RUN python -m playwright install chromium

# Fail the build here rather than at run time if the Playwright driver cannot
# load its shared libraries.  `playwright --version` starts the bundled Node
# binary, so it exercises exactly the code path that was breaking.
RUN python -m playwright --version

# --- Application code --------------------------------------------------------
COPY browser_automation/ /app/browser_automation/
# The monitor file name contains spaces.  It MUST be copied using the JSON
# (exec) form: in the shell form, BuildKit splits the source on whitespace
# before the quotes are honoured, so `"work-order-monitor 22 1.html"` is
# shredded into `"work-order-monitor`, `22` and `1.html"` and the build dies
# with "unexpected end of statement while looking for matching double-quote".
# The JSON form is parsed as a JSON array, so the spaces are preserved.
# It is renamed to index.html so the static server serves it at "/".
COPY ["work-order-monitor 22 1.html", "/app/monitor/index.html"]
COPY docker/entrypoint-monitor.sh /app/docker/entrypoint-monitor.sh
COPY docker/monitor-server.py /app/docker/monitor-server.py
RUN chmod +x /app/docker/entrypoint-monitor.sh /app/docker/monitor-server.py

# Export output lives on a volume so the finished XLSX survives restarts.
RUN mkdir -p /data /app/monitor
VOLUME ["/data"]

EXPOSE 8765 8080

# Default to the export server; Compose overrides the command per service.
CMD ["python", "/app/browser_automation/eam_server.py", "--host", "0.0.0.0", "--port", "8765"]
