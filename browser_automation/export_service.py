#!/usr/bin/env python3
"""
Export Service - Export functions for the EAM server.

Extracted from eam_server.py to separate concerns.
"""

import os
import threading
import time
from pathlib import Path
from typing import Dict, Any, Optional
import asyncio
import threading as _threading

# Directory where finished exports are written. In Docker this is a mounted
# volume so the XLSX survives a restart of the container.
BASE_DIR = Path(__file__).parent.resolve()
EXPORT_DIR = Path(os.environ.get('EXPORT_DIR', str(BASE_DIR))).resolve()
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

# Default Chrome DevTools Protocol endpoint
DEFAULT_CDP_ENDPOINT = os.environ.get('CDP_ENDPOINT', 'http://127.0.0.1:9222').strip()

# The EAM host
DEFAULT_EAM_BASE_URL = os.environ.get(
    'EAM_BASE_URL', 'https://se2.eam.hxgnsmartcloud.com').strip()


async def async_export(
    params: Dict[str, Any],
    shutdown_event: Optional[_threading.Event] = None,
) -> Dict[str, Any]:
    """Run the export asynchronously.

    This is the async version of the export logic for use in async contexts.
    """
    from browser_automation.eam_export import EAMExporter, read_eam_xlsx, WorkOrderRecord, AssetRecord, write_xlsx
    from browser_automation.eam_export import EAM_WO_HEADER_MAP, EAM_ASSET_HEADER_MAP
    from browser_automation.eam_locators import get_environment_config, DEFAULT_ENVIRONMENT

    # Check shutdown flag before starting
    if shutdown_event and shutdown_event.is_set():
        return {'status': 'failed', 'error': 'Cancelled: server shutting down'}

    base_url = params.get('baseUrl', DEFAULT_EAM_BASE_URL)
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
    if not cdp_endpoint:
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
        return {'status': 'failed', 'error': str(exc)}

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

        # Check shutdown before sign-in
        if shutdown_event and shutdown_event.is_set():
            return {'status': 'failed', 'error': 'Cancelled: server shutting down'}

        # Reuse an existing EAM session when there is one; otherwise sign
        # in through SSO. This works for both a locally launched browser
        # and the shared Chrome container used by Docker Compose.
        signed_in = await exporter.ensure_signed_in(username, password)
        if not signed_in:
            return {
                'status': 'failed',
                'error': 'No EAM session and no credentials - sign in to EAM first',
            }

        # Check shutdown after sign-in
        if shutdown_event and shutdown_event.is_set():
            return {'status': 'failed', 'error': 'Cancelled: server shutting down'}

        work_orders = []
        assets = []

        if include_workorders:
            if use_download:
                wo_output = str(output_path.with_name(output_path.stem + '_workorders.xlsx'))
                await exporter.export_work_orders_via_download(wo_output)
                # Check shutdown after work order download
                if shutdown_event and shutdown_event.is_set():
                    return {'status': 'failed', 'error': 'Cancelled: server shutting down'}
                # Read the downloaded file, mapping EAM headers to internal keys
                work_orders = read_eam_xlsx(
                    wo_output, EAM_WO_HEADER_MAP,
                    known_fields=set(WorkOrderRecord().__annotations__))
                print(f"Read {len(work_orders)} work orders from {wo_output}")
            else:
                work_orders = await exporter.export_work_orders(0)

        # Check shutdown after work orders
        if shutdown_event and shutdown_event.is_set():
            return {'status': 'failed', 'error': 'Cancelled: server shutting down'}

        if include_assets:
            if use_download:
                asset_output = str(output_path.with_name(output_path.stem + '_assets.xlsx'))
                await exporter.export_assets_via_download(asset_output)
                # Check shutdown after asset download
                if shutdown_event and shutdown_event.is_set():
                    return {'status': 'failed', 'error': 'Cancelled: server shutting down'}
                assets = read_eam_xlsx(
                    asset_output, EAM_ASSET_HEADER_MAP,
                    known_fields=set(AssetRecord().__annotations__))
                print(f"Read {len(assets)} assets from {asset_output}")
            else:
                assets = await exporter.export_assets(0)

        # Check shutdown before writing output
        if shutdown_event and shutdown_event.is_set():
            return {'status': 'failed', 'error': 'Cancelled: server shutting down'}

        # Write combined XLSX
        write_xlsx(work_orders, assets, output)
        print(f"Export complete: {output}")

        return {
            'status': 'done',
            'output': str(output_path),
            'fileName': output_path.name,
            'workOrderCount': len(work_orders),
            'assetCount': len(assets),
            'environment': env_config['environment'],
            'tenant': env_config['tenant'],
        }


# Synchronous wrapper for backward compatibility
def run_export(params: Dict[str, Any]) -> Dict[str, Any]:
    """Run the export in a synchronous context (uses asyncio.run)."""
    import threading
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(async_export(params, shutdown_event=None))
    raise RuntimeError(
        "run_export cannot be used while an event loop is running; "
        "await async_export() instead")


import threading