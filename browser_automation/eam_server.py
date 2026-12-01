#!/usr/bin/env python3
"""
EAM Export HTTP Server
======================
A simple HTTP server that can trigger the Playwright export from the browser.
Run this in a terminal, then the "Run Playwright Export" button in the 
Work Order Monitor can call it via fetch().

Usage:
    python eam_server.py --port 8765

Then in the browser, the export button will POST to http://localhost:8765/export
"""

import asyncio
import json
import sys
import os
import time
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
import threading
import subprocess

# Add parent directory to path
BASE_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(BASE_DIR))

try:
    from eam_export import EAMExporter
    from eam_locators import EAM_ENVIRONMENTS, DEFAULT_ENVIRONMENT, get_environment_config
except ImportError:
    print("Could not import EAMExporter. Make sure eam_export.py is in the same directory.")
    sys.exit(1)


# Default Chrome DevTools Protocol endpoint.  Inside Docker Compose this is
# the `chromium` service; on a workstation it is the locally launched Chrome.
# The browser UI can override it per-request by passing `endpoint`.
DEFAULT_CDP_ENDPOINT = os.environ.get('CDP_ENDPOINT', 'http://127.0.0.1:9222').strip()

# Directory where finished exports are written.  In Docker this is a mounted
# volume so the XLSX survives a restart of the container.
EXPORT_DIR = Path(os.environ.get('EXPORT_DIR', str(BASE_DIR))).resolve()
EXPORT_DIR.mkdir(parents=True, exist_ok=True)


# Tracks the state of the most recent export so the browser can poll for
# completion and then download the finished file automatically.
EXPORT_STATE = {
    'status': 'idle',      # idle | running | done | failed
    'output': None,        # absolute path of the finished file
    'fileName': None,      # basename to save as in the browser
    'error': None,
    'startedAt': None,
    'finishedAt': None,
    'workOrderCount': 0,
    'assetCount': 0,
    'environment': DEFAULT_ENVIRONMENT,
    'tenant': None,
}
STATE_LOCK = threading.Lock()


def set_export_state(**kwargs):
    with STATE_LOCK:
        EXPORT_STATE.update(kwargs)


def check_cdp(endpoint: str):
    """Check whether a Chrome DevTools Protocol endpoint is reachable.

    Returns (reachable, detail).  Uses the HTTP /json/version endpoint that
    Chrome exposes on its remote-debugging port.
    """
    import urllib.request
    import urllib.error

    url = endpoint.rstrip('/') + '/json/version'
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        browser = data.get('Browser', 'Chrome')
        return True, browser
    except urllib.error.HTTPError as exc:
        return False, f'HTTP {exc.code}'
    except Exception as exc:
        return False, str(exc)


class EAMExportHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def _send_json(self, code, payload):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path

        if route == '/status':
            with STATE_LOCK:
                state = dict(EXPORT_STATE)
            self._send_json(200, state)
            return

        if route == '/cdp-status':
            # Report whether a Chrome instance with remote debugging is
            # reachable, so the monitor can show an accurate connection badge.
            # An empty `endpoint` means "use the server's configured default".
            endpoint = parse_qs(urlparse(self.path).query).get('endpoint', [''])[0].strip()
            endpoint = endpoint or DEFAULT_CDP_ENDPOINT
            reachable, detail = check_cdp(endpoint)
            self._send_json(200, {'reachable': reachable, 'endpoint': endpoint, 'detail': detail})
            return

        if route == '/environments':
            # List the selectable EAM environments (TST / PRD) and their
            # resolved login URLs so the monitor can populate its picker.
            self._send_json(200, {
                'default': DEFAULT_ENVIRONMENT,
                'environments': {
                    key: get_environment_config(environment=key)
                    for key in sorted(EAM_ENVIRONMENTS)
                },
            })
            return

        if route == '/download':
            with STATE_LOCK:
                output = EXPORT_STATE.get('output')
                file_name = EXPORT_STATE.get('fileName')
                status = EXPORT_STATE.get('status')
            if status != 'done' or not output:
                self._send_json(409, {'error': 'No completed export available yet'})
                return
            path = Path(output)
            if not path.exists():
                self._send_json(404, {'error': f'Export file missing: {output}'})
                return
            data = path.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Content-Disposition', f'attachment; filename="{file_name or path.name}"')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)
            return

        if route == '/':
            self._send_json(200, {'service': 'EAM Export Server', 'status': 'ok'})
            return

        self.send_error(404)

    def do_POST(self):
        if self.path == '/export':
            content_length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(content_length).decode('utf-8')
            
            try:
                params = json.loads(body)
            except json.JSONDecodeError:
                self.send_error(400, 'Invalid JSON')
                return
            
            # Run export in background thread
            set_export_state(status='running', error=None, output=None,
                             fileName=None, startedAt=time.time())
            thread = threading.Thread(target=self.run_export, args=(params,), daemon=True)
            thread.start()
            
            self.send_response(202)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({'status': 'started', 'message': 'Export started in background'}).encode())
        else:
            self.send_error(404)
    
    def run_export(self, params):
        """Run the export in a separate thread with its own event loop."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.async_export(params))
        except Exception as e:
            print(f"Export FAILED: {type(e).__name__}: {e}", flush=True)
            import traceback
            traceback.print_exc()
            set_export_state(status='failed', error=f'{type(e).__name__}: {e}',
                             finishedAt=time.time())
        finally:
            loop.close()
    
    async def async_export(self, params):
        base_url = params.get('baseUrl', 'https://se2.eam.hxgnsmartcloud.com')
        environment = params.get('environment', DEFAULT_ENVIRONMENT)
        tenant = params.get('tenant')
        include_workorders = params.get('includeWorkOrders', True)
        include_assets = params.get('includeAssets', False)
        output = params.get('output', 'eam_export.xlsx')
        headless = params.get('headless', False)
        use_download = params.get('useDownload', True)
        cdp_endpoint = params.get('cdpEndpoint')
        username = params.get('username')
        password = params.get('password')

        # An empty CDP endpoint from the browser means "use the server default".
        if cdp_endpoint is not None and not str(cdp_endpoint).strip():
            cdp_endpoint = DEFAULT_CDP_ENDPOINT
        # Fall back to the server's credentials when the browser did not send
        # any (the browser deliberately never sends secrets).
        username = username or os.environ.get('EAM_USERNAME')
        password = password or os.environ.get('EAM_PASSWORD')

        # Resolve the environment (TST / PRD) up front so an invalid
        # environment fails fast with a clear message.
        try:
            env_config = get_environment_config(
                environment=environment, tenant=tenant, base_url=base_url)
        except ValueError as exc:
            set_export_state(status='failed', error=str(exc), finishedAt=time.time())
            print(f"Export FAILED: {exc}", flush=True)
            return

        # Resolve every output path against EXPORT_DIR up front so the file
        # the browser downloads is the same file we just wrote, regardless of
        # the server's working directory.
        output_path = Path(output)
        if not output_path.is_absolute():
            output_path = EXPORT_DIR / output_path
        output = str(output_path)

        print(f"Starting export: environment={env_config['environment']} "
              f"tenant={env_config['tenant']} "
              f"workorders={include_workorders}, assets={include_assets}")

        async with EAMExporter(base_url, headless=headless, cdp_endpoint=cdp_endpoint,
                               environment=env_config['environment'],
                               tenant=env_config['tenant']) as exporter:
            # Give the exporter the credentials so it can recover an expired
            # EAM session by itself.
            exporter.username = username
            exporter.password = password

            # Reuse an existing EAM session when there is one; otherwise sign
            # in through SSO.  This works for both a locally launched browser
            # and the shared Chrome container used by Docker Compose.
            signed_in = await exporter.ensure_signed_in(username, password)
            if not signed_in:
                set_export_state(status='failed',
                                 error='No EAM session and no credentials - sign in to EAM first',
                                 finishedAt=time.time())
                return

            work_orders = []
            assets = []

            if include_workorders:
                if use_download:
                    wo_output = str(output_path.with_name(output_path.stem + '_workorders.xlsx'))
                    await exporter.export_work_orders_via_download(wo_output)
                    # Read the downloaded file, mapping EAM headers to internal keys
                    from eam_export import read_eam_xlsx, EAM_WO_HEADER_MAP, WorkOrderRecord
                    work_orders = read_eam_xlsx(
                        wo_output, EAM_WO_HEADER_MAP,
                        known_fields=set(WorkOrderRecord().__annotations__))
                    print(f"Read {len(work_orders)} work orders from {wo_output}")
                else:
                    work_orders = await exporter.export_work_orders(0)

            if include_assets:
                if use_download:
                    asset_output = str(output_path.with_name(output_path.stem + '_assets.xlsx'))
                    await exporter.export_assets_via_download(asset_output)
                    from eam_export import read_eam_xlsx, EAM_ASSET_HEADER_MAP, AssetRecord
                    assets = read_eam_xlsx(
                        asset_output, EAM_ASSET_HEADER_MAP,
                        known_fields=set(AssetRecord().__annotations__))
                    print(f"Read {len(assets)} assets from {asset_output}")
                else:
                    assets = await exporter.export_assets(0)

            # Write combined XLSX
            from eam_export import write_xlsx
            write_xlsx(work_orders, assets, output)
            print(f"Export complete: {output}")

            set_export_state(
                status='done',
                output=str(output_path),
                fileName=output_path.name,
                workOrderCount=len(work_orders),
                assetCount=len(assets),
                environment=env_config['environment'],
                tenant=env_config['tenant'],
                finishedAt=time.time(),
            )
            print(f"Export ready for download: {output_path}", flush=True)


def run_server(port=8765, host='0.0.0.0'):
    server = HTTPServer((host, port), EAMExportHandler)
    print(f"EAM Export Server running on http://{host}:{port}")
    print(f"Default CDP endpoint: {DEFAULT_CDP_ENDPOINT}")
    print("POST to /export with JSON body to trigger export")
    print("Example:")
    print('  curl -X POST http://localhost:8765/export \\')
    print('    -H "Content-Type: application/json" \\')
    print('    -d \'{"baseUrl": "https://se2.eam.hxgnsmartcloud.com", "includeWorkOrders": true, "output": "eam_export.xlsx"}\'')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.shutdown()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='EAM Export HTTP Server')
    parser.add_argument('--port', type=int, default=8765, help='Port to listen on')
    parser.add_argument('--host', default='0.0.0.0',
                        help='Interface to bind (0.0.0.0 for containers)')
    args = parser.parse_args()
    run_server(args.port, args.host)