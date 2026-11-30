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
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import threading
import subprocess

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

try:
    from eam_export import EAMExporter
except ImportError:
    print("Could not import EAMExporter. Make sure eam_export.py is in the same directory.")
    sys.exit(1)


class EAMExportHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
    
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
            thread = threading.Thread(target=self.run_export, args=(params,))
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
        finally:
            loop.close()
    
    async def async_export(self, params):
        base_url = params.get('baseUrl', 'https://se2.eam.hxgnsmartcloud.com')
        include_workorders = params.get('includeWorkOrders', True)
        include_assets = params.get('includeAssets', False)
        output = params.get('output', 'eam_export.xlsx')
        headless = params.get('headless', False)
        use_download = params.get('useDownload', True)
        cdp_endpoint = params.get('cdpEndpoint')
        username = params.get('username')
        password = params.get('password')
        
        print(f"Starting export: workorders={include_workorders}, assets={include_assets}")
        
        async with EAMExporter(base_url, headless=headless, cdp_endpoint=cdp_endpoint) as exporter:
            if not cdp_endpoint and username and password:
                await exporter.login_sso(username, password)
            elif cdp_endpoint:
                print("Using existing browser session via CDP")
            else:
                print("Warning: No credentials and no CDP endpoint")
                return
            
            work_orders = []
            assets = []
            
            if include_workorders:
                if use_download:
                    wo_output = output.replace('.xlsx', '_workorders.xlsx')
                    await exporter.export_work_orders_via_download(wo_output)
                    # Read the downloaded file
                    import openpyxl
                    wb = openpyxl.load_workbook(wo_output)
                    ws = wb.active
                    headers = [cell.value for cell in ws[1]]
                    for row in ws.iter_rows(min_row=2, values_only=True):
                        work_orders.append(dict(zip(headers, row)))
                else:
                    work_orders = await exporter.export_work_orders(0)
            
            if include_assets:
                assets = await exporter.export_assets(0)
            
            # Write combined XLSX
            from eam_export import write_xlsx
            write_xlsx(work_orders, assets, output)
            print(f"Export complete: {output}")


def run_server(port=8765):
    server = HTTPServer(('localhost', port), EAMExportHandler)
    print(f"EAM Export Server running on http://localhost:{port}")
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
    args = parser.parse_args()
    run_server(args.port)