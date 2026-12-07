#!/usr/bin/env python3
"""
EAM Header Mapping - Canonical Header Definitions
==================================================

Single source of truth for all EAM column header mappings.
Eliminates duplication across eam_export.py, xlsx.py, and the Work Order Monitor.

Structure:
- WORKORDER_HEADER_MAP: EAM export column header -> internal field name
- ASSET_HEADER_MAP: EAM export column header -> internal field name
- OUTPUT_HEADERS: internal field name -> human-readable label (matches EAM's own labels)
- PRD_EXTRA_WORKORDER_HEADERS: Additional headers seen in PRD but not TST
- PRD_EXTRA_ASSET_HEADERS: Additional headers seen in PRD but not TST
"""

import re
import html
from typing import Any, Dict, List, Optional, Set

# ============================================================
# Work Order Header Map
# Maps EAM export column headers (lowercased) to internal field names
# ============================================================
WORKORDER_HEADER_MAP: Dict[str, str] = {
    'work order': 'wo',
    'wo': 'wo',
    'workorder': 'wo',
    'wo #': 'wo',
    'wo#': 'wo',
    'equip custom descript': 'equipDesc',
    'equipment description': 'equipDesc',
    'equip description': 'equipDesc',
    'equipment': 'equipment',
    'equip #': 'equipment',
    'equip no': 'equipment',
    'room#': 'room',
    'room': 'room',
    'room #': 'room',
    'assigned to': 'assignedTo',
    'equip model': 'model',
    'model': 'model',
    'equip serial#': 'serial',
    'serial#': 'serial',
    'serial': 'serial',
    'status': 'status',
    'service contact': 'serviceContact',
    'rc code': 'rcCode',
    'ipm schedule': 'ipmSchedule',
    'sched. start date': 'schedStart',
    'sched start date': 'schedStart',
    'scheduled start date': 'schedStart',
    'elect. class/type': 'elecClass',
    'elect class/type': 'elecClass',
    'description': 'description',
    'location': 'location',
    'organization': 'org',
    'priority': 'priority',
    'responsibility centre name': 'rcName',
    'responsibility center name': 'rcName',
    'equip h&s impact': 'hs',
    'equip h&amp;s impact': 'hs',  # HTML-escaped variant
    'oem site/system id': 'oem',
}

# ============================================================
# Asset Header Map
# Maps EAM export column headers (lowercased) to internal field names
# ============================================================
ASSET_HEADER_MAP: Dict[str, str] = {
    'asset id': 'asset_id',
    'asset #': 'asset_id',
    'asset no': 'asset_id',
    'asset': 'asset_id',
    'description': 'description',
    'custom description': 'custom_description',
    'asset description': 'description',
    'asset type': 'asset_type',
    'type': 'asset_type',
    'building': 'building',
    'manufacturer': 'manufacturer',
    'manufacturer name': 'manufacturer',
    'serial number': 'serial_number',
    'serial no': 'serial_number',
    'install date': 'install_date',
    'commission date': 'install_date',
    'warranty expiry': 'warranty_expiry',
    'replace year estim.': 'warranty_expiry',
    'cost center': 'cost_center',
    'cost centre': 'cost_center',
    'department': 'department',
    'criticality': 'criticality',
    'condition': 'condition',
    'equipment model': 'model',
    'model': 'model',
    'room': 'room',
    'room#': 'room',
    'location': 'location',
    'location (site-bld-flr)': 'location',
    'organization': 'organization',
    'rc code': 'rcCode',
    'responsibility centre name': 'rcName',
    'responsibility center name': 'rcName',
    'status': 'status',
    'service contact': 'serviceContact',
    'agent name': 'agent_name',
    'description code': 'description_code',
}

# ============================================================
# PRD-Only Extra Headers (not present in TST)
# These are additional columns that PRD exposes. They are mapped
# to slugified field names so no PRD data is silently dropped.
# ============================================================
PRD_EXTRA_WORKORDER_HEADERS: Dict[str, str] = {
    'purchase order number': 'purchase_order_number',
    'requisition number': 'requisition_number',
    'work type': 'work_type',
    'work class': 'work_class',
    'problem code': 'problem_code',
    'cause code': 'cause_code',
    'remedy code': 'remedy_code',
    'downtime hours': 'downtime_hours',
    'actual hours': 'actual_hours',
    'estimated hours': 'estimated_hours',
    'labor cost': 'labor_cost',
    'material cost': 'material_cost',
    'contractor cost': 'contractor_cost',
    'total cost': 'total_cost',
    'requested by': 'requested_by',
    'requested date': 'requested_date',
    'promised date': 'promised_date',
    'completed date': 'completed_date',
    'closed date': 'closed_date',
    'closed by': 'closed_by',
    'supervisor': 'supervisor',
    'planner': 'planner',
    'safety plan': 'safety_plan',
    'permit required': 'permit_required',
    'permit number': 'permit_number',
    'shutdown required': 'shutdown_required',
    'outage number': 'outage_number',
    'tag number': 'tag_number',
    'isolation point': 'isolation_point',
    'hazard id': 'hazard_id',
    'risk assessment': 'risk_assessment',
    'job safety analysis': 'job_safety_analysis',
}

PRD_EXTRA_ASSET_HEADERS: Dict[str, str] = {
    'purchase order': 'purchase_order',
    'purchase date': 'purchase_date',
    'purchase cost': 'purchase_cost',
    'po number': 'po_number',
    'vendor': 'vendor',
    'vendor name': 'vendor_name',
    'barcode': 'barcode',
    'tag': 'tag',
    'parent asset': 'parent_asset',
    'parent asset id': 'parent_asset_id',
    'asset hierarchy': 'asset_hierarchy',
    'latitude': 'latitude',
    'longitude': 'longitude',
    'gps coordinates': 'gps_coordinates',
    'floor': 'floor',
    'floor level': 'floor_level',
    'area': 'area',
    'zone': 'zone',
    'sub location': 'sub_location',
    'warranty provider': 'warranty_provider',
    'warranty type': 'warranty_type',
    'service contract': 'service_contract',
    'contract number': 'contract_number',
    'contract expiry': 'contract_expiry',
    'inspection frequency': 'inspection_frequency',
    'last inspection': 'last_inspection',
    'next inspection': 'next_inspection',
    'compliance status': 'compliance_status',
    'regulatory id': 'regulatory_id',
    'certification': 'certification',
    'certification expiry': 'certification_expiry',
    'calibration required': 'calibration_required',
    'last calibration': 'last_calibration',
    'next calibration': 'next_calibration',
}

# ============================================================
# Output Headers
# Internal field name -> human-readable label (matches EAM's own export labels)
# ============================================================
OUTPUT_HEADERS: Dict[str, str] = {
    # Work orders
    'wo': 'Work Order',
    'equipDesc': 'Equip Custom Descript',
    'equipment': 'Equipment',
    'room': 'Room#',
    'assignedTo': 'Assigned To',
    'model': 'Equip Model',
    'serial': 'Equip Serial#',
    'status': 'Status',
    'serviceContact': 'Service Contact',
    'rcCode': 'RC Code',
    'ipmSchedule': 'IPM Schedule',
    'schedStart': 'Sched. Start Date',
    'elecClass': 'Elect. Class/Type',
    'description': 'Description',
    'location': 'Location',
    'org': 'Organization',
    'priority': 'Priority',
    'rcName': 'Responsibility Centre Name',
    'hs': 'Equip H&S Impact',
    'oem': 'OEM Site/System ID',
    # Assets
    'asset_id': 'Asset ID',
    'custom_description': 'Custom Description',
    'asset_type': 'Asset Type',
    'building': 'Building',
    'serial_number': 'Serial Number',
    'install_date': 'Install Date',
    'warranty_expiry': 'Warranty Expiry',
    'cost_center': 'Cost Center',
    'department': 'Department',
    'criticality': 'Criticality',
    'condition': 'Condition',
    'agent_name': 'Agent Name',
    'description_code': 'Description Code',
}

# PRD extra output headers (slugified -> human readable)
for k, v in PRD_EXTRA_WORKORDER_HEADERS.items():
    OUTPUT_HEADERS[v] = ' '.join(word.capitalize() for word in v.split('_'))
for k, v in PRD_EXTRA_ASSET_HEADERS.items():
    OUTPUT_HEADERS[v] = ' '.join(word.capitalize() for word in v.split('_'))

# ============================================================
# Combined Maps (for backwards compatibility)
# ============================================================
# Combined map: workorder takes precedence for overlapping keys
COMBINED_HEADER_MAP = {**ASSET_HEADER_MAP, **WORKORDER_HEADER_MAP}

# Full maps including PRD extras
FULL_WORKORDER_HEADER_MAP = {**WORKORDER_HEADER_MAP, **PRD_EXTRA_WORKORDER_HEADERS}
FULL_ASSET_HEADER_MAP = {**ASSET_HEADER_MAP, **PRD_EXTRA_ASSET_HEADERS}
FULL_COMBINED_HEADER_MAP = {**FULL_ASSET_HEADER_MAP, **FULL_WORKORDER_HEADER_MAP}

# ============================================================
# Public API (matching xlsx.py's exported names for backwards compatibility)
# ============================================================
EAM_WO_HEADER_MAP = WORKORDER_HEADER_MAP
EAM_ASSET_HEADER_MAP = ASSET_HEADER_MAP
EAM_HEADER_MAP = COMBINED_HEADER_MAP
EAM_OUTPUT_HEADERS = OUTPUT_HEADERS

# ============================================================
# Helper Functions
# ============================================================

def get_workorder_headers(include_prd: bool = False) -> Dict[str, str]:
    """
    Get the work order header map.

    Args:
        include_prd: If True, include PRD-only extra headers.

    Returns:
        Dictionary mapping EAM export column headers (lowercased) to internal field names.
    """
    if include_prd:
        return FULL_WORKORDER_HEADER_MAP.copy()
    return WORKORDER_HEADER_MAP.copy()


def get_asset_headers(include_prd: bool = False) -> Dict[str, str]:
    """
    Get the asset header map.

    Args:
        include_prd: If True, include PRD-only extra headers.

    Returns:
        Dictionary mapping EAM export column headers (lowercased) to internal field names.
    """
    if include_prd:
        return FULL_ASSET_HEADER_MAP.copy()
    return ASSET_HEADER_MAP.copy()


def get_output_headers() -> Dict[str, str]:
    """
    Get the output header map (internal field name -> human-readable label).

    Returns:
        Dictionary mapping internal field names to human-readable column labels.
    """
    return OUTPUT_HEADERS.copy()


def get_combined_headers(include_prd: bool = False) -> Dict[str, str]:
    """
    Get the combined header map (work orders take precedence).

    Args:
        include_prd: If True, include PRD-only extra headers.

    Returns:
        Combined dictionary for backwards compatibility.
    """
    if include_prd:
        return FULL_COMBINED_HEADER_MAP.copy()
    return COMBINED_HEADER_MAP.copy()


def normalize_header(text: Any) -> str:
    """Normalize an EAM column header for lookup."""
    raw = '' if text is None else str(text)
    return re.sub(r'\s+', ' ', html.unescape(raw).strip())


def slugify_header(text: str) -> str:
    """Turn an arbitrary EAM column header into a safe internal field name."""
    slug = re.sub(r'[^a-z0-9]+', '_', str(text).strip().lower()).strip('_')
    return slug or 'field'


def label_for_field(field: str) -> str:
    """Human-readable column label for an internal field name."""
    if field in OUTPUT_HEADERS:
        return OUTPUT_HEADERS[field]
    return ' '.join(word.capitalize() for word in field.split('_') if word)


def map_eam_headers(
    headers: List[Any],
    header_map: Optional[Dict[str, str]] = None,
    known_fields: Optional[Set[str]] = None,
    include_prd: bool = False
) -> List[Optional[str]]:
    """
    Translate EAM export column headers into internal field names.

    Args:
        headers: List of column headers from EAM export.
        header_map: Optional custom header map. Defaults to combined map.
        known_fields: Set of known internal field names (prevents collisions).
        include_prd: If True and no custom header_map, use full map with PRD extras.

    Returns:
        List of mapped internal field names (None for unmappable headers).
    """
    if header_map is None:
        header_map = get_combined_headers(include_prd=include_prd)

    if known_fields is None:
        from dataclasses import fields
        from browser_automation.xlsx import WorkOrderRecord, AssetRecord
        known_fields = set(f.name for f in fields(WorkOrderRecord)) | \
                       set(f.name for f in fields(AssetRecord))

    mapped = []
    used = set()
    for h in headers:
        if h is None:
            mapped.append(None)
            continue
        text = normalize_header(h)
        if text in known_fields:
            mapped.append(text)
            used.add(text)
            continue
        key = header_map.get(text.lower())
        if key is None:
            key = slugify_header(text)
            if key in known_fields or key in used:
                suffix = 2
                while f'{key}_{suffix}' in known_fields or f'{key}_{suffix}' in used:
                    suffix += 1
                key = f'{key}_{suffix}'
        mapped.append(key)
        used.add(key)
    return mapped


# ============================================================
# JSON-Serializable Dict for /headers endpoint
# ============================================================

def get_headers_json() -> Dict[str, Any]:
    """
    Return all header maps as a JSON-serializable dictionary.
    Used by the /headers HTTP endpoint.
    """
    return {
        'workorder': get_workorder_headers(),
        'asset': get_asset_headers(),
        'output': get_output_headers(),
        'workorder_prd_extra': PRD_EXTRA_WORKORDER_HEADERS,
        'asset_prd_extra': PRD_EXTRA_ASSET_HEADERS,
        'combined': get_combined_headers(),
        'full_combined': get_combined_headers(include_prd=True),
    }


if __name__ == '__main__':
    import json
    print(json.dumps(get_headers_json(), indent=2))