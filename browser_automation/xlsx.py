#!/usr/bin/env python3
"""
EAM XLSX Module
===============
Handles XLSX generation, header mapping, and IPM input/result processing.
"""

import re
import html
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Set

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

try:
    from dataclasses import dataclass, asdict
except ImportError:
    # Python < 3.7 fallback
    from dataclasses import dataclass
    def asdict(obj):
        return {k: getattr(obj, k) for k in obj.__annotations__}

# Import canonical header maps
from browser_automation.headers import (
    EAM_WO_HEADER_MAP,
    EAM_ASSET_HEADER_MAP,
    EAM_HEADER_MAP,
    EAM_OUTPUT_HEADERS,
    PRD_EXTRA_WORKORDER_HEADERS,
    PRD_EXTRA_ASSET_HEADERS,
    FULL_WORKORDER_HEADER_MAP,
    FULL_ASSET_HEADER_MAP,
    FULL_COMBINED_HEADER_MAP,
    normalize_header,
    slugify_header,
    label_for_field,
    map_eam_headers,
)


# ============================================================
# Data Classes
# ============================================================

@dataclass
class WorkOrderRecord:
    wo: str = ""
    equipDesc: str = ""
    equipment: str = ""
    room: str = ""
    assignedTo: str = ""
    model: str = ""
    serial: str = ""
    status: str = ""
    serviceContact: str = ""
    rcCode: str = ""
    ipmSchedule: str = ""
    schedStart: str = ""
    elecClass: str = ""
    description: str = ""
    location: str = ""
    org: str = ""
    priority: str = ""
    rcName: str = ""
    hs: str = ""
    oem: str = ""


@dataclass
class AssetRecord:
    asset_id: str = ""
    description: str = ""
    custom_description: str = ""
    asset_type: str = ""
    status: str = ""
    location: str = ""
    building: str = ""
    room: str = ""
    manufacturer: str = ""
    model: str = ""
    serial_number: str = ""
    install_date: str = ""
    warranty_expiry: str = ""
    cost_center: str = ""
    department: str = ""
    criticality: str = ""
    condition: str = ""
    agent_name: str = ""
    description_code: str = ""


# ============================================================
# IPM Change Processing (IPM_CHANGE_SPEC.md)
# ============================================================
IPM_INPUT_SHEET = "IPM Changes"
IPM_OUTPUT_SHEET = "IPM Results"

# Header aliases for the IPM Changes input sheet.  Header names are matched
# case-insensitively after trimming (IPM_CHANGE_SPEC.md section 1).
IPM_HEADER_ALIASES = {
    "asset_number": {"asset number", "asset_number", "asset", "asset no", "asset #"},
    "current_ipm": {"current ipm", "current_ipm", "current ipm code", "old ipm"},
    "new_ipm_code": {"new ipm code", "new_ipm_code", "new ipm", "ipm code", "target ipm"},
    "new_ipm_date": {"new ipm date", "new_ipm_date", "ipm date", "effective date"},
    "notes": {"notes", "note", "comments"},
}

# Reverse lookup: any accepted alias (case-insensitive) -> canonical key.
# Built once so read_ipm_input does not scan the alias sets per column.
IPM_HEADER_LOOKUP = {
    alias.lower(): canonical
    for canonical, aliases in IPM_HEADER_ALIASES.items()
    for alias in aliases
}

# Output sheet columns (IPM Results sheet).
IPM_RESULT_COLUMNS = [
    "Asset Number", "Current IPM", "New IPM Code", "New IPM Date",
    "Status", "Error Message", "Notes",
]

# grid_columns.ppm column indexes: 0 == "IPM", 9 == "Due Date".
IPM_CODE_COL = 0


# ============================================================
# XLSX Reading Functions
# ============================================================

def read_eam_xlsx(path: str, header_map: Optional[Dict[str, str]] = None,
                  known_fields: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    """Read an EAM-exported XLSX into a list of dicts keyed by internal field names.

    ``header_map`` selects which EAM header translation table to use
    (work orders vs assets).  Defaults to the combined map.

    Unrecognised columns (PRD has many more fields than TST) are preserved
    under a slugified key rather than being dropped.
    """
    header_map = header_map or EAM_HEADER_MAP
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = list(rows[0])
    col_map = map_eam_headers(headers, header_map, known_fields)
    records = []
    for row in rows[1:]:
        if row is None or all(v is None or str(v).strip() == '' for v in row):
            continue
        rec = {}
        for idx, key in enumerate(col_map):
            if not key:
                continue
            value = row[idx] if idx < len(row) else None
            if value is None:
                value = ''
            elif isinstance(value, datetime):
                value = value.strftime('%Y-%m-%d')
            rec[key] = value
        # A work order row is identified by its WO number; an asset row by its
        # asset id.  Keep the row if either is present.
        if rec.get('wo') or rec.get('asset_id'):
            records.append(rec)
    return records


def read_ipm_input(path: str) -> List[Dict[str, str]]:
    """Read the 'IPM Changes' input sheet into a list of dicts.

    Header names are matched case-insensitively after trimming, per the
    IPM change spreadsheet contract (IPM_CHANGE_SPEC.md section 1).
    Rows without an asset number are skipped.
    """
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[IPM_INPUT_SHEET] if IPM_INPUT_SHEET in wb.sheetnames else wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    col_map = []
    for h in rows[0]:
        text = normalize_header(h)
        col_map.append(IPM_HEADER_LOOKUP.get(text.lower()) if text else None)
    if not any(col_map):
        raise RuntimeError(
            "Input spreadsheet has no recognizable header row "
            "(expected: Asset Number, Current IPM, New IPM Code, New IPM Date)."
        )
    records = []
    for row in rows[1:]:
        if row is None or all(v is None or str(v).strip() == '' for v in row):
            continue
        rec = {}
        for idx, key in enumerate(col_map):
            if not key:
                continue
            value = row[idx] if idx < len(row) else None
            rec[key] = '' if value is None else str(value).strip()
        if rec.get('asset_number'):
            records.append(rec)
    return records


# ============================================================
# XLSX Writing Functions
# ============================================================

def _collect_fields(records: List[Dict], base_fields: List[str]) -> List[str]:
    """Return the base fields plus any extra fields present in the records.

    PRD exposes many more columns than TST.  Rather than dropping them, the
    extra fields are appended to the sheet so no data is lost.
    """
    fields = list(base_fields)
    seen = set(fields)
    for record in records:
        for key in record.keys():
            if key and key not in seen:
                seen.add(key)
                fields.append(key)
    return fields


def _write_sheet(ws, records: List[Dict], fields: List[str]):
    """Write a styled sheet with the given field order."""
    headers = [label_for_field(f) for f in fields]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    for row_idx, record in enumerate(records, 2):
        for col_idx, field in enumerate(fields, 1):
            ws.cell(row=row_idx, column=col_idx, value=record.get(field, ""))

    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except Exception:
                pass
        ws.column_dimensions[column].width = min(max_length + 2, 50)


def write_xlsx(work_orders: List[Dict], assets: List[Dict], output_path: str):
    """Write work orders and assets to XLSX with formatting.

    Column headers use the same human-readable labels EAM uses in its own
    export, so the Work Order Monitor can import the file directly.

    Any fields beyond the known set (PRD has many more columns than TST)
    are appended to the relevant sheet instead of being discarded.
    """
    wb = openpyxl.Workbook()

    # Work Orders sheet
    if work_orders:
        ws_wo = wb.active
        ws_wo.title = "Work Orders"
        wo_fields = _collect_fields(work_orders, list(WorkOrderRecord().__annotations__.keys()))
        _write_sheet(ws_wo, work_orders, wo_fields)

    # Assets sheet
    if assets:
        if work_orders:
            ws_asset = wb.create_sheet("Assets")
        else:
            ws_asset = wb.active
            ws_asset.title = "Assets"
        asset_fields = _collect_fields(assets, list(AssetRecord().__annotations__.keys()))
        _write_sheet(ws_asset, assets, asset_fields)

    wb.save(output_path)
    print(f"\nXLSX saved to: {output_path}")


def write_ipm_results(results: List[Dict[str, str]], output_path: str) -> str:
    """Write per-asset IPM change results to the 'IPM Results' sheet."""
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = IPM_OUTPUT_SHEET

    for c, header in enumerate(IPM_RESULT_COLUMNS, 1):
        cell = ws.cell(row=1, column=c, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="4472C4", end_color="4472C4",
                                fill_type="solid")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    for r, rec in enumerate(results, 2):
        for c, col in enumerate(IPM_RESULT_COLUMNS, 1):
            ws.cell(row=r, column=c, value=rec.get(col, ""))
        # Colour the Status cell so OK/FAILED is visible at a glance.
        status_cell = ws.cell(row=r, column=5)
        if rec.get("Status") == "OK":
            status_cell.fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE",
                                           fill_type="solid")
            status_cell.font = Font(color="006100", bold=True)
        else:
            status_cell.fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE",
                                           fill_type="solid")
            status_cell.font = Font(color="9C0006", bold=True)

    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except Exception:
                pass
        ws.column_dimensions[column].width = min(max_length + 2, 60)

    wb.save(str(out_path))
    print(f"XLSX saved to: {out_path}")
    return str(out_path)

@dataclass
class WorkOrderRecord:
    wo: str = ""
    equipDesc: str = ""
    equipment: str = ""
    room: str = ""
    assignedTo: str = ""
    model: str = ""
    serial: str = ""
    status: str = ""
    serviceContact: str = ""
    rcCode: str = ""
    ipmSchedule: str = ""
    schedStart: str = ""
    elecClass: str = ""
    description: str = ""
    location: str = ""
    org: str = ""
    priority: str = ""
    rcName: str = ""
    hs: str = ""
    oem: str = ""


@dataclass
class AssetRecord:
    asset_id: str = ""
    description: str = ""
    custom_description: str = ""
    asset_type: str = ""
    status: str = ""
    location: str = ""
    building: str = ""
    room: str = ""
    manufacturer: str = ""
    model: str = ""
    serial_number: str = ""
    install_date: str = ""
    warranty_expiry: str = ""
    cost_center: str = ""
    department: str = ""
    criticality: str = ""
    condition: str = ""
    agent_name: str = ""
    description_code: str = ""


# ============================================================
# IPM Change Processing (IPM_CHANGE_SPEC.md)
# ============================================================
IPM_INPUT_SHEET = "IPM Changes"
IPM_OUTPUT_SHEET = "IPM Results"

# Header aliases for the IPM Changes input sheet.  Header names are matched
# case-insensitively after trimming (IPM_CHANGE_SPEC.md section 1).
IPM_HEADER_ALIASES = {
    "asset_number": {"asset number", "asset_number", "asset", "asset no", "asset #"},
    "current_ipm": {"current ipm", "current_ipm", "current ipm code", "old ipm"},
    "new_ipm_code": {"new ipm code", "new_ipm_code", "new ipm", "ipm code", "target ipm"},
    "new_ipm_date": {"new ipm date", "new_ipm_date", "ipm date", "effective date"},
    "notes": {"notes", "note", "comments"},
}

# Reverse lookup: any accepted alias (case-insensitive) -> canonical key.
# Built once so read_ipm_input does not scan the alias sets per column.
IPM_HEADER_LOOKUP = {
    alias.lower(): canonical
    for canonical, aliases in IPM_HEADER_ALIASES.items()
    for alias in aliases
}

# Output sheet columns (IPM Results sheet).
IPM_RESULT_COLUMNS = [
    "Asset Number", "Current IPM", "New IPM Code", "New IPM Date",
    "Status", "Error Message", "Notes",
]

# grid_columns.ppm column indexes: 0 == "IPM", 9 == "Due Date".
IPM_CODE_COL = 0


# ============================================================
# XLSX Reading Functions
# ============================================================

def read_eam_xlsx(path: str, header_map: Optional[Dict[str, str]] = None,
                  known_fields: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    """Read an EAM-exported XLSX into a list of dicts keyed by internal field names.

    ``header_map`` selects which EAM header translation table to use
    (work orders vs assets).  Defaults to the combined map.

    Unrecognised columns (PRD has many more fields than TST) are preserved
    under a slugified key rather than being dropped.
    """
    header_map = header_map or EAM_HEADER_MAP
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = list(rows[0])
    col_map = map_eam_headers(headers, header_map, known_fields)
    records = []
    for row in rows[1:]:
        if row is None or all(v is None or str(v).strip() == '' for v in row):
            continue
        rec = {}
        for idx, key in enumerate(col_map):
            if not key:
                continue
            value = row[idx] if idx < len(row) else None
            if value is None:
                value = ''
            elif isinstance(value, datetime):
                value = value.strftime('%Y-%m-%d')
            rec[key] = value
        # A work order row is identified by its WO number; an asset row by its
        # asset id.  Keep the row if either is present.
        if rec.get('wo') or rec.get('asset_id'):
            records.append(rec)
    return records


def read_ipm_input(path: str) -> List[Dict[str, str]]:
    """Read the 'IPM Changes' input sheet into a list of dicts.

    Header names are matched case-insensitively after trimming, per the
    IPM change spreadsheet contract (IPM_CHANGE_SPEC.md section 1).
    Rows without an asset number are skipped.
    """
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[IPM_INPUT_SHEET] if IPM_INPUT_SHEET in wb.sheetnames else wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    col_map = []
    for h in rows[0]:
        text = normalize_header(h)
        col_map.append(IPM_HEADER_LOOKUP.get(text.lower()) if text else None)
    if not any(col_map):
        raise RuntimeError(
            "Input spreadsheet has no recognizable header row "
            "(expected: Asset Number, Current IPM, New IPM Code, New IPM Date)."
        )
    records = []
    for row in rows[1:]:
        if row is None or all(v is None or str(v).strip() == '' for v in row):
            continue
        rec = {}
        for idx, key in enumerate(col_map):
            if not key:
                continue
            value = row[idx] if idx < len(row) else None
            rec[key] = '' if value is None else str(value).strip()
        if rec.get('asset_number'):
            records.append(rec)
    return records


# ============================================================
# XLSX Writing Functions
# ============================================================

def _collect_fields(records: List[Dict], base_fields: List[str]) -> List[str]:
    """Return the base fields plus any extra fields present in the records.

    PRD exposes many more columns than TST.  Rather than dropping them, the
    extra fields are appended to the sheet so no data is lost.
    """
    fields = list(base_fields)
    seen = set(fields)
    for record in records:
        for key in record.keys():
            if key and key not in seen:
                seen.add(key)
                fields.append(key)
    return fields


def _write_sheet(ws, records: List[Dict], fields: List[str]):
    """Write a styled sheet with the given field order."""
    headers = [label_for_field(f) for f in fields]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    for row_idx, record in enumerate(records, 2):
        for col_idx, field in enumerate(fields, 1):
            ws.cell(row=row_idx, column=col_idx, value=record.get(field, ""))

    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except Exception:
                pass
        ws.column_dimensions[column].width = min(max_length + 2, 50)


def write_xlsx(work_orders: List[Dict], assets: List[Dict], output_path: str):
    """Write work orders and assets to XLSX with formatting.

    Column headers use the same human-readable labels EAM uses in its own
    export, so the Work Order Monitor can import the file directly.

    Any fields beyond the known set (PRD has many more columns than TST)
    are appended to the relevant sheet instead of being discarded.
    """
    wb = openpyxl.Workbook()

    # Work Orders sheet
    if work_orders:
        ws_wo = wb.active
        ws_wo.title = "Work Orders"
        wo_fields = _collect_fields(work_orders, list(WorkOrderRecord().__annotations__.keys()))
        _write_sheet(ws_wo, work_orders, wo_fields)

    # Assets sheet
    if assets:
        if work_orders:
            ws_asset = wb.create_sheet("Assets")
        else:
            ws_asset = wb.active
            ws_asset.title = "Assets"
        asset_fields = _collect_fields(assets, list(AssetRecord().__annotations__.keys()))
        _write_sheet(ws_asset, assets, asset_fields)

    wb.save(output_path)
    print(f"\nXLSX saved to: {output_path}")


def write_ipm_results(results: List[Dict[str, str]], output_path: str) -> str:
    """Write per-asset IPM change results to the 'IPM Results' sheet."""
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = IPM_OUTPUT_SHEET

    for c, header in enumerate(IPM_RESULT_COLUMNS, 1):
        cell = ws.cell(row=1, column=c, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="4472C4", end_color="4472C4",
                                fill_type="solid")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    for r, rec in enumerate(results, 2):
        for c, col in enumerate(IPM_RESULT_COLUMNS, 1):
            ws.cell(row=r, column=c, value=rec.get(col, ""))
        # Colour the Status cell so OK/FAILED is visible at a glance.
        status_cell = ws.cell(row=r, column=5)
        if rec.get("Status") == "OK":
            status_cell.fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE",
                                           fill_type="solid")
            status_cell.font = Font(color="006100", bold=True)
        else:
            status_cell.fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE",
                                           fill_type="solid")
            status_cell.font = Font(color="9C0006", bold=True)

    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except Exception:
                pass
        ws.column_dimensions[column].width = min(max_length + 2, 60)

    wb.save(str(out_path))
    print(f"XLSX saved to: {out_path}")
    return str(out_path)
