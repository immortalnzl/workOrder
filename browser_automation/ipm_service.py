#!/usr/bin/env python3
"""
IPM Service - IPM change processing functions.

Extracted from eam_server.py to separate concerns.
"""

from pathlib import Path
from typing import List, Dict, Any

# Lazy import for openpyxl - only import when available
try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill
except ImportError:
    openpyxl = None
    Font = None
    PatternFill = None

# Default mode for IPM changes
DEFAULT_IPM_MODE = "delete_create"


def _write_ipm_input(path: Path, rows: List[Dict[str, Any]]) -> None:
    """Write the IPM change rows to an 'IPM Changes' input sheet.

    Headers (IPM_CHANGE_SPEC.md section 1):
    Asset Number, Current IPM, New IPM Code, New IPM Date, Notes
    """
    if openpyxl is None:
        raise ImportError("openpyxl is required for _write_ipm_input")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "IPM Changes"
    headers = ["Asset Number", "Current IPM", "New IPM Code", "New IPM Date", "Notes"]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(
            start_color="4472C4", end_color="4472C4", fill_type="solid")
    for row_idx, row in enumerate(rows, 2):
        ws.cell(row=row_idx, column=1, value=row.get('Asset Number', ''))
        ws.cell(row=row_idx, column=2, value=row.get('Current IPM', ''))
        ws.cell(row=row_idx, column=3, value=row.get('New IPM Code', ''))
        ws.cell(row=row_idx, column=4, value=row.get('New IPM Date', ''))
        ws.cell(row=row_idx, column=5, value=row.get('Notes', ''))
    wb.save(str(path))


async def process_ipm_changes_async(
    job_id: str,
    input_path: str,
    output_path: str,
    cdp_endpoint: str,
    environment: str,
    tenant: str,
    username: str,
    password: str,
    shutdown_event=None,
    mode: str = DEFAULT_IPM_MODE,
) -> Dict[str, Any]:
    """Process a batch of IPM changes over CDP and write a result XLSX.

    Delegates to process_ipm_changes (imported from ipm_changer), which
    drives the browser automation: open each asset record, switch to the
    IPM Schedules tab, edit the matching grid row, save. Results are
    written to output_path by process_ipm_changes itself.
    """
    # Import here to avoid circular imports
    from browser_automation.ipm_changer import process_ipm_changes

    # Check shutdown flag before starting
    if shutdown_event and shutdown_event.is_set():
        return {'status': 'failed', 'error': 'Cancelled: server shutting down'}

    print(f"Starting IPM change job {job_id}: environment={environment} "
          f"tenant={tenant} input={input_path} mode={mode}")

    try:
        result = await process_ipm_changes(
            input_path, output_path,
            cdp_endpoint=cdp_endpoint,
            environment=environment,
            tenant=tenant,
            username=username,
            password=password,
            mode=mode,
        )
    except Exception as e:
        if shutdown_event and shutdown_event.is_set():
            return {'status': 'failed', 'error': 'Cancelled: server shutting down'}
        else:
            return {'status': 'failed', 'error': f'{type(e).__name__}: {e}'}

    # Check shutdown after processing
    if shutdown_event and shutdown_event.is_set():
        return {'status': 'failed', 'error': 'Cancelled: server shutting down'}

    total = int(result.get('total', 0) or 0)
    done = int(result.get('done', 0) or 0)
    return {
        'status': 'done',
        'total': total,
        'done': done,
        'output': str(output_path),
        'fileName': Path(output_path).name,
        'job_id': job_id,
        'environment': environment,
        'tenant': tenant,
    }


# Synchronous wrapper for backward compatibility
def process_ipm_changes_sync(
    job_id: str,
    input_path: str,
    output_path: str,
    cdp_endpoint: str,
    environment: str,
    tenant: str,
    username: str,
    password: str,
    shutdown_event=None,
) -> Dict[str, Any]:
    """Synchronous wrapper around process_ipm_changes_async."""
    import asyncio
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(process_ipm_changes_async(
            job_id, input_path, output_path, cdp_endpoint,
            environment, tenant, username, password, shutdown_event))
    raise RuntimeError(
        "process_ipm_changes_sync cannot be used while an event loop is running; "
        "await process_ipm_changes_async() instead")