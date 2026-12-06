#!/usr/bin/env python3
"""
EAM Export Script
=================
Uses Playwright to sign into EAM, navigate to Work Orders and Assets,
paginate through all records, and export to XLSX.

Based on actual Playwright Codegen recording of the workflow:
1. Navigate to EAM login page
2. SSO login via Microsoft Entra ID
3. Navigate to COMMON page
4. Click Work -> Work Orders
5. Select "My Work Monitor" from search dropdown
6. Click refresh button
7. Click export button to download XLSX

Usage:
    python eam_export.py --include-workorders --include-assets --output eam_export.xlsx
    python eam_export.py --include-workorders --output workorders.xlsx
    python eam_export.py --include-assets --output assets.xlsx

Session Reuse (connect to existing browser):
    python eam_export.py --include-workorders --cdp-endpoint http://localhost:9222 --output workorders.xlsx
"""

import asyncio
import argparse
import sys
import os
import re
import html
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
from urllib.parse import urlparse

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

try:
    from playwright.async_api import async_playwright, Page, Frame, BrowserContext
except ImportError:
    print("Playwright not installed. Run: pip install playwright && playwright install chromium")
    sys.exit(1)

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
except ImportError:
    print("openpyxl not installed. Run: pip install openpyxl")
    sys.exit(1)

# Import locators template
try:
    from eam_locators import (
        WO_LOCATORS,
        ASSET_LOCATORS,
        ASSET_RECORD_LOCATORS,
        COMMON_LOCATORS,
        EAM_ENVIRONMENTS,
        DEFAULT_ENVIRONMENT,
        get_environment_config,
    )
except ImportError:
    print("eam_locators.py not found. Copy from template and fill in locators from Codegen.")
    sys.exit(1)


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


# Maps the human-readable column headers EAM puts in its own export file
# onto the internal field names used by WorkOrderRecord / AssetRecord.
# Keys are lower-cased header text.
#
# Work orders and assets are mapped separately because several headers are
# ambiguous (e.g. 'Description' means a different thing on each sheet).
EAM_WO_HEADER_MAP = {
    'work order': 'wo', 'wo': 'wo', 'workorder': 'wo', 'wo #': 'wo', 'wo#': 'wo',
    'equip custom descript': 'equipDesc', 'equipment description': 'equipDesc',
    'equip description': 'equipDesc',
    'equipment': 'equipment', 'equip #': 'equipment', 'equip no': 'equipment',
    'room#': 'room', 'room': 'room', 'room #': 'room',
    'assigned to': 'assignedTo',
    'equip model': 'model', 'model': 'model',
    'equip serial#': 'serial', 'serial#': 'serial', 'serial': 'serial',
    'status': 'status',
    'service contact': 'serviceContact',
    'rc code': 'rcCode',
    'ipm schedule': 'ipmSchedule',
    'sched. start date': 'schedStart', 'sched start date': 'schedStart',
    'scheduled start date': 'schedStart',
    'elect. class/type': 'elecClass', 'elect class/type': 'elecClass',
    'description': 'description',
    'location': 'location',
    'organization': 'org',
    'priority': 'priority',
    'responsibility centre name': 'rcName',
    'responsibility center name': 'rcName',
    'equip h&s impact': 'hs', 'equip h&s impact': 'hs',
    'oem site/system id': 'oem',
}

EAM_ASSET_HEADER_MAP = {
    'asset id': 'asset_id', 'asset #': 'asset_id', 'asset no': 'asset_id',
    'asset': 'asset_id',
    'description': 'description',
    'custom description': 'custom_description',
    'asset description': 'description',
    'asset type': 'asset_type', 'type': 'asset_type',
    'building': 'building',
    'manufacturer': 'manufacturer', 'manufacturer name': 'manufacturer',
    'serial number': 'serial_number', 'serial no': 'serial_number',
    'install date': 'install_date',
    'commission date': 'install_date',
    'warranty expiry': 'warranty_expiry',
    'replace year estim.': 'warranty_expiry',
    'cost center': 'cost_center', 'cost centre': 'cost_center',
    'department': 'department',
    'criticality': 'criticality',
    'condition': 'condition',
    'equipment model': 'model', 'model': 'model',
    'room': 'room', 'room#': 'room',
    'location': 'location', 'location (site-bld-flr)': 'location',
    'organization': 'organization',
    'rc code': 'rcCode',
    'responsibility centre name': 'rcName',
    'responsibility center name': 'rcName',
    'status': 'status',
    'service contact': 'serviceContact',
    'agent name': 'agent_name',
    'description code': 'description_code',
}

# Backwards-compatible combined map (work orders take precedence).
EAM_HEADER_MAP = {**EAM_ASSET_HEADER_MAP, **EAM_WO_HEADER_MAP}


# Human-readable column labels used when writing the combined export file.
# These match the labels EAM itself uses, so the Work Order Monitor's
# HEADER_MAP can read the file without any extra translation.
EAM_OUTPUT_HEADERS = {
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


# ---------------------------------------------------------------------------
# IPM change processing (IPM_CHANGE_SPEC.md)
# ---------------------------------------------------------------------------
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


def normalize_header(text: Any) -> str:
    """Normalize an EAM column header for lookup.

    EAM writes some headers HTML-escaped (e.g. 'Equip H&S Impact'), so
    unescape first, then collapse whitespace and strip.
    """
    raw = '' if text is None else str(text)
    return re.sub(r'\s+', ' ', html.unescape(raw).strip())


def slugify_header(text: str) -> str:
    """Turn an arbitrary EAM column header into a safe internal field name.

    Used for headers that are not in the known maps (PRD has many more
    columns than TST).  Keeping them means no PRD data is silently lost.
    """
    slug = re.sub(r'[^a-z0-9]+', '_', str(text).strip().lower()).strip('_')
    return slug or 'field'


def label_for_field(field: str) -> str:
    """Human-readable column label for an internal field name.

    Known fields use EAM's own labels; PRD-only fields get a title-cased
    version of their slug (e.g. 'purchase_order_number' -> 'Purchase Order Number').
    """
    if field in EAM_OUTPUT_HEADERS:
        return EAM_OUTPUT_HEADERS[field]
    return ' '.join(word.capitalize() for word in field.split('_') if word)


def map_eam_headers(headers: List[Any], header_map: Optional[Dict[str, str]] = None,
                    known_fields: Optional[set] = None) -> List[Optional[str]]:
    """Translate EAM export column headers into internal field names.

    Headers that are already internal field names (e.g. 'wo', 'equipDesc')
    are passed through unchanged so a round-trip through write_xlsx() works.
    Headers that are not recognised are kept under a slugified name so
    environment-specific columns (e.g. PRD-only fields) survive the export.

    ``known_fields`` limits which names are treated as already-internal.
    It should be scoped to the dataset being read so a work-order column
    does not collide with an asset-only field.
    """
    header_map = header_map or EAM_HEADER_MAP
    if known_fields is None:
        known_fields = set(WorkOrderRecord().__annotations__) | set(AssetRecord().__annotations__)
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
            # Avoid colliding with a known field or an earlier slug.
            if key in known_fields or key in used:
                suffix = 2
                while f'{key}_{suffix}' in known_fields or f'{key}_{suffix}' in used:
                    suffix += 1
                key = f'{key}_{suffix}'
        mapped.append(key)
        used.add(key)
    return mapped


def read_eam_xlsx(path: str, header_map: Optional[Dict[str, str]] = None,
                  known_fields: Optional[set] = None) -> List[Dict[str, Any]]:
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


class EAMExporter:
    def __init__(self, base_url: str, headless: bool = False, cdp_endpoint: Optional[str] = None,
                 environment: str = DEFAULT_ENVIRONMENT, tenant: Optional[str] = None):
        self.environment = str(environment or DEFAULT_ENVIRONMENT).strip().upper()
        self.env_config = get_environment_config(
            environment=self.environment,
            tenant=tenant,
            base_url=base_url or COMMON_LOCATORS["eam_base_url"],
        )
        self.base_url = self.env_config["base_url"]
        self.tenant = self.env_config["tenant"]
        self.login_url = self.env_config["login_url"]
        self.headless = headless
        self.cdp_endpoint = cdp_endpoint
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self._owns_browser = cdp_endpoint is None  # Only close browser if we created it
        # Optional credentials, used only to recover an expired EAM session.
        self.username: Optional[str] = None
        self.password: Optional[str] = None
        
    async def __aenter__(self):
        self.playwright = await async_playwright().start()
        
        if self.cdp_endpoint:
            # Connect to existing browser via CDP
            print(f"Connecting to existing browser at {self.cdp_endpoint}...")
            self.browser = await self.playwright.chromium.connect_over_cdp(self.cdp_endpoint)
            # Get the first context and page, or create new ones
            if self.browser.contexts:
                self.context = self.browser.contexts[0]
            else:
                self.context = await self.browser.new_context(
                    viewport={'width': 1920, 'height': 1080},
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                )
            # Reuse an existing tab - never open a new one.  Prefer a tab that
            # is already on the EAM host so the signed-in session is reused.
            self.page = self._pick_existing_page()
            print(f"Connected to existing browser session (tab: {self.page.url[:80]})")
        else:
            # Launch new browser
            self.browser = await self.playwright.chromium.launch(headless=self.headless)
            self.context = await self.browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            )
            self.page = await self.context.new_page()
        return self

    def _pick_existing_page(self) -> Page:
        """Return an existing tab to drive, preferring one already on EAM.

        Opening a fresh tab would lose the signed-in EAM session and clutter
        the user's browser, so always reuse what is already open.
        """
        pages = self.context.pages
        if not pages:
            return self.context.new_page()
        host = urlparse(self.base_url).netloc
        for pg in pages:
            if host and host in (pg.url or ''):
                return pg
        return pages[0]
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._owns_browser and self.browser:
            await self.browser.close()
        elif not self._owns_browser and self.browser:
            # Just disconnect, don't close the browser
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
    
    async def login_sso(self, username: str, password: str):
        """Handle Microsoft Entra ID SSO login.

        Works both for a browser we launched ourselves and for one we
        attached to over CDP (the Docker deployment signs in through the
        shared Chrome container).
        """
        print(f"Navigating to EAM login page ({self.environment})...")
        # Use the environment-specific login URL (tenant code differs TST/PRD).
        # 'networkidle' is unreliable on the EAM shell (it holds long-lived
        # connections), so wait for 'domcontentloaded' instead.
        await self.page.goto(self.login_url, wait_until='domcontentloaded')

        # Wait for Microsoft login page
        await self.page.wait_for_selector(COMMON_LOCATORS["sso_username"], timeout=30000)

        print("Entering credentials...")
        await self.page.fill(COMMON_LOCATORS["sso_username"], username)
        await self.page.click(COMMON_LOCATORS["sso_next"])

        await self.page.wait_for_selector(COMMON_LOCATORS["sso_password"], timeout=15000)
        await self.page.fill(COMMON_LOCATORS["sso_password"], password)
        await self.page.click(COMMON_LOCATORS["sso_signin"])

        # Handle "Stay signed in?" prompt
        try:
            await self.page.wait_for_selector(COMMON_LOCATORS["sso_stay_signed_in"], timeout=10000)
            await self.page.click(COMMON_LOCATORS["sso_stay_signed_in"])
        except:
            pass  # Prompt may not appear

        # Wait for redirect to EAM main page
        await self.wait_for_network_idle()
        print("Login complete!")

    async def ensure_signed_in(self, username: Optional[str] = None,
                               password: Optional[str] = None) -> bool:
        """Make sure the browser holds a valid EAM session.

        Returns True when a session is available.  If the current page is
        already inside the EAM shell the existing session is reused; only
        when it is not do we perform an SSO login (which needs credentials).
        """
        current = (self.page.url or '').lower()
        if '/web/base/' in current and 'logindisp' not in current:
            print("Existing EAM session detected - reusing it.")
            return True

        if not (username and password):
            print("No EAM session and no credentials available.")
            return False

        print("No EAM session - performing SSO login...")
        await self.login_sso(username, password)
        return True
    
    async def wait_for_network_idle(self, timeout_ms: int = 15000) -> None:
        """Wait for network idle, but never fail because of it.

        The EAM shell keeps long-lived connections open, so 'networkidle' can
        time out even though the page is fully usable.  Treat a timeout as
        "good enough" instead of aborting the export.
        """
        try:
            await self.page.wait_for_load_state('networkidle', timeout=timeout_ms)
        except Exception:
            pass

    async def wait_for_mask_clear(self, timeout_ms: int = 60000) -> None:
        """Wait until the ExtJS loading mask is gone.

        ExtJS renders a full-screen ``div.x-mask`` while a grid loads.  It
        intercepts pointer events, so any click attempted while it is up
        fails with "intercepts pointer events".
        """
        deadline = timeout_ms
        waited = 0
        while waited < deadline:
            masks = self.page.locator('div.x-mask:visible')
            try:
                if await masks.count() == 0:
                    return
            except Exception:
                return
            await self.page.wait_for_timeout(500)
            waited += 500
        print("Warning: ExtJS loading mask still present after timeout")

    async def get_frame_by_sfn(self, sfn: str, timeout_ms: int = 30000) -> Frame:
        """Return the iframe whose URL carries SYSTEM_FUNCTION_NAME=<sfn>.

        The EAM shell keeps several tab iframes alive at once (START CENTRE,
        Assets, Parts, ...), so a generic ``iframe[name^='uxtabiframe-']``
        selector resolves to the wrong one.  The function code in the iframe
        URL is the only stable discriminator.
        """
        deadline = timeout_ms
        waited = 0
        while waited < deadline:
            for frame in self.page.frames:
                if f'SYSTEM_FUNCTION_NAME={sfn}' in frame.url:
                    return frame
            await self.page.wait_for_timeout(1000)
            waited += 1000
        raise RuntimeError(
            f"Could not find the '{sfn}' iframe (current URL: {self.page.url})."
        )

    async def get_work_order_frame(self) -> Frame:
        """Get the work order list iframe (WSJOBS)."""
        return await self.get_frame_by_sfn(WO_LOCATORS["sfn"])

    async def get_list_frame(self) -> Frame:
        """Backwards-compatible alias for :meth:`get_work_order_frame`."""
        return await self.get_work_order_frame()

    async def reveal_grid_toolbar(self, frame) -> None:
        """Click 'Expand Right' so the grid toolbar (and export button) is rendered.

        The 'Save Grid To Excel' button only exists in the DOM after the grid
        toolbar is expanded.  ExtJS ids are dynamic, so we locate the control by
        its stable tooltip text.
        """
        expand = frame.locator(WO_LOCATORS["expand_right_button"])
        if await expand.count() == 0:
            raise RuntimeError(
                "Could not find the 'Expand Right' button in the Work Orders frame."
            )
        print("Clicking 'Expand Right' to reveal the grid toolbar...")
        await expand.first.click()
        # Give the grid toolbar time to render
        await self.page.wait_for_timeout(5000)

    async def goto_eam_shell(self, username: Optional[str] = None,
                             password: Optional[str] = None):
        """Navigate to the EAM login URL and wait for the shell to settle.

        The login URL bounces through the Microsoft Entra SSO redirect chain
        before landing on /web/base/COMMON.  Waiting for 'domcontentloaded'
        catches the intermediate SSO page, so poll until the URL settles.

        If the session has expired and credentials are available, sign in
        automatically instead of failing.  This is what lets the Docker
        deployment recover on its own after the SSO session times out.
        """
        print(f"Navigating to login URL to establish session ({self.environment})...")
        await self.page.goto(self.login_url, wait_until='domcontentloaded')

        deadline_ms = 60000
        waited = 0
        while waited < deadline_ms:
            url = self.page.url.lower()
            if 'login.microsoftonline.com' in url or 'samlconnect' in url:
                # Give the SSO redirect a chance to bounce back to EAM.
                await self.page.wait_for_timeout(2000)
                waited += 2000
                continue
            if '/web/base/common' in url:
                return
            await self.page.wait_for_timeout(1000)
            waited += 1000

        current_url = self.page.url.lower()
        if 'login.microsoftonline.com' in current_url or 'samlconnect' in current_url:
            if username and password:
                print("EAM session expired - signing in again...")
                await self.login_sso(username, password)
                # login_sso leaves us on the EAM shell; confirm it loaded.
                await self.page.wait_for_timeout(3000)
                if '/web/base/common' in (self.page.url or '').lower():
                    return
            raise RuntimeError(
                "Not signed in to EAM. Please sign in using the Chrome window "
                "(started with --remote-debugging-port=9222) and try again."
            )
        raise RuntimeError(
            f"EAM shell did not load (current URL: {self.page.url})."
        )

    async def wait_for_tab(self, tab_name: str, timeout_ms: int = 60000):
        """Wait until a top-level EAM tab is present and visible.

        The EAM shell renders its tab strip asynchronously, so 'networkidle'
        can fire before the tabs exist.  Poll explicitly instead.
        """
        locator = self.page.get_by_role("tab", name=tab_name)
        deadline = timeout_ms
        waited = 0
        while waited < deadline:
            try:
                if await locator.count() > 0 and await locator.first.is_visible():
                    return locator.first
            except Exception:
                pass
            await self.page.wait_for_timeout(1000)
            waited += 1000
        raise RuntimeError(
            f"Could not find the '{tab_name}' tab (current URL: {self.page.url}). "
            "The EAM session may have expired - please sign in again."
        )

    async def click_tab(self, tab_name: str, timeout_ms: int = 60000):
        """Click a top-level EAM tab, tolerating the ExtJS loading mask.

        The shell renders a full-page ``div.x-mask`` while it loads, and that
        mask intercepts pointer events, so a plain ``click()`` times out with
        "intercepts pointer events".  Wait for the mask to clear first, then
        fall back to a forced click if it reappears mid-click.
        """
        tab = await self.wait_for_tab(tab_name, timeout_ms=timeout_ms)
        await self.wait_for_mask_clear(timeout_ms=30000)
        try:
            await tab.click(timeout=30000)
        except Exception as exc:
            if "intercepts pointer events" not in str(exc):
                raise
            print(f"  (loading mask intercepted the '{tab_name}' click - forcing)")
            await self.wait_for_mask_clear(timeout_ms=60000)
            await tab.click(timeout=30000, force=True)
        return tab

    async def navigate_to_work_orders(self):
        """Navigate to Work Orders using the recorded workflow."""
        # Check if we're already on the EAM shell (not on login page)
        current_url = (self.page.url or '').lower()
        if 'logindisp' in current_url or 'login.microsoftonline.com' in current_url:
            # Need to establish session first
            await self.goto_eam_shell(self.username, self.password)
        else:
            # Already on EAM shell, just ensure we're on COMMON page
            if '/web/base/common' not in current_url:
                await self.page.goto(f"{self.base_url}/web/base/COMMON", wait_until='domcontentloaded')
                await self.page.wait_for_timeout(3000)

        print("Clicking Work Orders tab...")
        await self.click_tab("Work Orders")

        # Wait for the iframe to load
        await self.page.wait_for_timeout(8000)
        await self.wait_for_mask_clear()

        frame = await self.get_work_order_frame()

        # 'My Work Monitor' is the default dataspy view - no dropdown needed.
        # Expand Right reveals the grid toolbar containing the export button.
        await self.reveal_grid_toolbar(frame)

        # Wait for data to load
        await self.wait_for_network_idle()
        await self.page.wait_for_timeout(2000)

        return frame

    async def export_work_orders_via_download(self, output_path: str) -> str:
        """Export work orders by clicking the export button and downloading the XLSX."""
        print("\n=== Exporting Work Orders via Download ===")

        frame = await self.navigate_to_work_orders()

        # 'Save Grid To Excel' - stable class uft-id-gridexportexcel
        export = frame.locator(WO_LOCATORS["export_button"])
        if await export.count() == 0:
            export = frame.locator(WO_LOCATORS["export_button_fallback"])
        if await export.count() == 0:
            raise RuntimeError(
                "Could not find the 'Save Grid To Excel' button after expanding "
                "the grid toolbar."
            )

        print("Clicking 'Save Grid To Excel' to download XLSX...")
        # Use expect_download to capture the download URL - click within iframe context
        # Increase timeout for download to start
        async with self.page.expect_download(timeout=120000) as download_info:
            await export.first.click()

        download = await download_info.value

        # The download artifact lives in /tmp (Playwright's temp dir) but our output
        # is on a Docker volume (/data). The artifact gets deleted before save_as()
        # can copy it across filesystems (EXDEV error). Instead, use the download URL
        # with page.request.get() which uses the browser's authenticated session.
        download_url = download.url
        print(f"Download URL: {download_url}")
        
        response = await self.page.request.get(download_url)
        if response.status != 200:
            raise RuntimeError(f"Failed to download file: HTTP {response.status}")
        
        body = await response.body()
        with open(output_path, 'wb') as f:
            f.write(body)

        print(f"Work orders exported to: {output_path} ({len(body)} bytes)")
        return output_path
    
    async def export_work_orders(self, max_records: int = 0) -> List[Dict]:
        """Export all work orders from WSJOBS (legacy method - paginate through listbox)."""
        print("\n=== Exporting Work Orders (Legacy Method) ===")

        # Navigate to Work Orders
        wo_url = f"{self.base_url}/web/base/loadmain?SYSTEM_FUNCTION_NAME=WSJOBS"
        await self.page.goto(wo_url, wait_until='networkidle')

        frame = await self.get_list_frame()

        # Wait for listbox to load
        await frame.locator(WO_LOCATORS["listbox"]).wait_for(state='visible', timeout=15000)

        records = await self.paginate_listbox(frame, max_records)
        print(f"Exported {len(records)} work orders")
        return records

    async def navigate_to_assets(self):
        """Navigate to the Assets tab and reveal the grid toolbar."""
        # Check if we're already on the EAM shell (not on login page)
        current_url = (self.page.url or '').lower()
        if 'logindisp' in current_url or 'login.microsoftonline.com' in current_url:
            # Need to establish session first
            await self.goto_eam_shell(self.username, self.password)
        else:
            # Already on EAM shell, just ensure we're on COMMON page
            if '/web/base/common' not in current_url:
                await self.page.goto(f"{self.base_url}/web/base/COMMON", wait_until='domcontentloaded')
                await self.page.wait_for_timeout(3000)

        print("Clicking Assets tab...")
        await self.click_tab("Assets")

        await self.page.wait_for_timeout(10000)
        await self.wait_for_mask_clear()
        frame = await self.get_frame_by_sfn(ASSET_LOCATORS["sfn"])

        # Expand Right reveals the grid toolbar containing the export button
        expand = frame.locator(ASSET_LOCATORS["expand_right_button"])
        if await expand.count() == 0:
            raise RuntimeError(
                "Could not find the 'Expand Right' button in the Assets frame."
            )
        print("Clicking 'Expand Right' to reveal the grid toolbar...")
        await expand.first.click()
        await self.page.wait_for_timeout(5000)
        await self.wait_for_mask_clear()

        await self.wait_for_network_idle()
        await self.page.wait_for_timeout(2000)
        return frame

    async def open_asset_record(self, asset_code: Optional[str] = None,
                                frame=None) -> Frame:
        """Open a single asset record and return the OSOBJA frame.

        The asset list grid's first two rows are placeholders
        (``-NOT APPLICABLE`` / ``-UNKNOWN``), so the default is the first
        genuine asset row.  Pass ``asset_code`` to target a specific asset.

        Opening the record requires clicking the row and then pressing
        "Expand Left" (``a.uft-id-collapseleft``) - "Expand Right" is the
        inverse and collapses the record panel back to the list.
        """
        if frame is None:
            frame = await self.navigate_to_assets()

        grid = frame.locator(ASSET_RECORD_LOCATORS["list_grid"]).filter(
            has=frame.locator(ASSET_RECORD_LOCATORS["list_grid_header_text"])
        ).first
        if await grid.count() == 0:
            raise RuntimeError("Could not find the asset list grid.")

        rows = grid.locator(ASSET_RECORD_LOCATORS["list_grid_row"])
        nrows = await rows.count()
        placeholders = set(ASSET_RECORD_LOCATORS["list_grid_placeholders"])

        target = None
        for i in range(nrows):
            cells = rows.nth(i).locator(ASSET_RECORD_LOCATORS["list_grid_cell"])
            if await cells.count() == 0:
                continue
            code = (await cells.first.inner_text()).strip()
            if not code or code in placeholders:
                continue
            if asset_code and code != str(asset_code).strip():
                continue
            target = (i, code)
            break

        if target is None:
            raise RuntimeError(
                f"Could not find asset {asset_code!r} in the asset list grid."
            )

        row_index, code = target
        print(f"Opening asset record {code!r}...")
        cell = rows.nth(row_index).locator(
            ASSET_RECORD_LOCATORS["list_grid_cell"]).first
        await cell.click(timeout=20000)
        await self.page.wait_for_timeout(7000)
        await self.wait_for_mask_clear()

        # "Expand Left" slides the record panel in.
        expand_left = frame.locator(ASSET_RECORD_LOCATORS["expand_left_button"])
        if await expand_left.count() == 0:
            raise RuntimeError(
                "Could not find the 'Expand Left' button - cannot open the "
                "asset record view."
            )
        await expand_left.first.click(timeout=15000)
        await self.page.wait_for_timeout(8000)
        await self.wait_for_mask_clear()

        header = await frame.evaluate(
            """() => {
                const o = {};
                ['pagetitle','recordcode','recorddesc'].forEach(k => {
                    const e = document.querySelector('.' + k);
                    o[k] = e ? (e.innerText || '').trim() : null;
                });
                return o;
            }"""
        )
        if header.get("recordcode") != code:
            raise RuntimeError(
                f"Record view shows {header.get('recordcode')!r} but "
                f"{code!r} was selected."
            )
        print(f"Asset record open: {code} - {header.get('recorddesc')}")
        return frame

    async def open_asset_record_tab(self, frame, tab_code: str,
                                    timeout_ms: int = 30000) -> None:
        """Activate one of the asset record's sub-tabs (e.g. 'evt')."""
        tab = frame.locator(
            f"[role=tab][class*='uft-id-tab-{tab_code}']"
        ).first
        if await tab.count() == 0:
            raise RuntimeError(f"Could not find the '{tab_code}' asset tab.")
        await tab.click(timeout=15000)
        await self.page.wait_for_timeout(4000)
        await self.wait_for_mask_clear()

    async def export_assets_via_download(self, output_path: str) -> str:
        """Export assets by clicking 'Save Grid To Excel' and downloading the XLSX."""
        print("\n=== Exporting Assets via Download ===")

        frame = await self.navigate_to_assets()

        export = frame.locator(ASSET_LOCATORS["export_button"])
        if await export.count() == 0:
            export = frame.locator(ASSET_LOCATORS["export_button_fallback"])
        if await export.count() == 0:
            raise RuntimeError(
                "Could not find the 'Save Grid To Excel' button after expanding "
                "the grid toolbar."
            )

        print("Clicking 'Save Grid To Excel' to download XLSX...")
        async with self.page.expect_download(timeout=180000) as download_info:
            await export.first.click()

        download = await download_info.value

        # The download artifact lives in /tmp (Playwright's temp dir) but our output
        # is on a Docker volume (/data). The artifact gets deleted before save_as()
        # can copy it across filesystems (EXDEV error). Instead, use the download URL
        # with page.request.get() which uses the browser's authenticated session.
        download_url = download.url
        print(f"Download URL: {download_url}")
        
        response = await self.page.request.get(download_url)
        if response.status != 200:
            raise RuntimeError(f"Failed to download file: HTTP {response.status}")
        
        body = await response.body()
        with open(output_path, 'wb') as f:
            f.write(body)

        print(f"Assets exported to: {output_path} ({len(body)} bytes)")
        return output_path

    async def export_assets(self, max_records: int = 0) -> List[Dict]:
        """Export all assets from OSOBJA (legacy method - paginate through listbox)."""
        print("\n=== Exporting Assets (Legacy Method) ===")

        # Navigate to Assets
        asset_url = f"{self.base_url}/web/base/loadmain?SYSTEM_FUNCTION_NAME=OSOBJA"
        await self.page.goto(asset_url, wait_until='networkidle')

        frame = await self.get_frame_by_sfn(ASSET_LOCATORS["sfn"])

        # Wait for listbox to load
        await frame.locator(ASSET_LOCATORS["listbox"]).wait_for(state='visible', timeout=15000)

        records = []
        processed = 0

        while True:
            options = frame.locator(ASSET_LOCATORS["listbox_options"])
            count = await options.count()

            if count == 0:
                print("No options found in asset listbox")
                break

            print(f"Found {count} asset options on current page")

            for i in range(count):
                if max_records and processed >= max_records:
                    break

                option = options.nth(i)
                asset_text = await option.text_content()
                print(f"  Processing {processed + 1}: {asset_text.strip()[:50]}")

                await option.click()
                await self.page.wait_for_timeout(500)

                record = await self.extract_asset_fields(frame)
                records.append(asdict(record))
                processed += 1

            if max_records and processed >= max_records:
                break

            next_btn = frame.locator(ASSET_LOCATORS["next_page"])
            if await next_btn.count() > 0 and await next_btn.is_enabled():
                print("  Going to next page...")
                await next_btn.click()
                await self.wait_for_network_idle()
                await self.page.wait_for_timeout(1000)
            else:
                print("  No more pages")
                break

        print(f"Exported {len(records)} assets")
        return records

    async def change_ipm_schedules(self, input_path: str, output_path: str,
                                   username: Optional[str] = None,
                                   password: Optional[str] = None
                                   ) -> Dict[str, Any]:
        """Process IPM schedule changes from an input spreadsheet.

        For every row of the ``IPM Changes`` sheet: (re)use the signed-in EAM
        session, open the asset record, switch to the IPM Schedules tab
        (tab code ``ppm``), edit the grid row matching ``Current IPM``, set the
        new IPM code and date, and save.  Per-asset OK/FAILED results are
        written to the ``IPM Results`` sheet of ``output_path``.

        When attached to Chromium over CDP the browser is only disconnected on
        exit (never closed), so the signed-in EAM session persists.
        """
        self.username = username
        self.password = password

        if not await self.ensure_signed_in(username, password):
            raise RuntimeError(
                "No EAM session and no credentials available - "
                "sign in to EAM first (--username/--password or the "
                "EAM_USERNAME/EAM_PASSWORD env vars)."
            )

        rows = read_ipm_input(input_path)
        total = len(rows)
        print(f"IPM change: {total} asset(s) to process "
              f"(environment={self.environment}, tenant={self.tenant})")

        results: List[Dict[str, str]] = []
        done = 0
        failed = 0

        edit_sel = ASSET_RECORD_LOCATORS["ipm_edit_button"]
        save_sel = ASSET_RECORD_LOCATORS["ipm_save_button"]
        cancel_sel = ASSET_RECORD_LOCATORS["ipm_cancel_button"]
        code_sel = ASSET_RECORD_LOCATORS["ipm_code_field"]
        date_sel = ASSET_RECORD_LOCATORS["ipm_date_field"]
        row_sel = ASSET_RECORD_LOCATORS["ipm_grid_row"]
        cell_sel = ASSET_RECORD_LOCATORS["ipm_grid_cell"]

        for idx, row in enumerate(rows, 1):
            asset = row.get("asset_number", "")
            current_ipm = row.get("current_ipm", "")
            new_ipm_code = row.get("new_ipm_code", "")
            new_ipm_date = row.get("new_ipm_date", "")
            notes = row.get("notes", "")
            result = {
                "Asset Number": asset,
                "Current IPM": current_ipm,
                "New IPM Code": new_ipm_code,
                "New IPM Date": new_ipm_date,
                "Status": "FAILED",
                "Error Message": "",
                "Notes": notes,
            }

            try:
                print(f"  [{idx}/{total}] {asset}: IPM {current_ipm} -> "
                      f"{new_ipm_code} ({new_ipm_date})")

                # Assets list frame -> open this asset's record view.
                list_frame = await self.navigate_to_assets()
                record_frame = await self.open_asset_record(asset, list_frame)

                # IPM Schedules tab (code "ppm").
                await self.open_asset_record_tab(record_frame, "ppm")
                await self.wait_for_mask_clear()

                # Wait for the IPM grid to render.
                grid = record_frame.locator(ASSET_RECORD_LOCATORS["grid"])
                try:
                    await grid.first.wait_for(state="visible", timeout=15000)
                except Exception:
                    print(f"    WARNING: IPM grid did not become visible for {asset}")

                # Find the row whose IPM column matches Current IPM.
                rows_loc = record_frame.locator(row_sel)
                target_row = None
                n = await rows_loc.count()
                for i in range(n):
                    cells = rows_loc.nth(i).locator(cell_sel)
                    if await cells.count() == 0:
                        continue
                    code_text = (await cells.nth(IPM_CODE_COL).inner_text()).strip()
                    if code_text and code_text == current_ipm:
                        target_row = rows_loc.nth(i)
                        break
                if target_row is None:
                    raise RuntimeError(
                        f"no IPM schedule row matches Current IPM {current_ipm!r}"
                    )

                # Select the row, then click its edit button: row-scoped first,
                # then a global edit button that applies to the selected row.
                await target_row.locator(cell_sel).first.click(timeout=20000)
                await self.wait_for_mask_clear()

                edit = target_row.locator(edit_sel)
                if await edit.count() == 0:
                    edit = record_frame.locator(edit_sel)
                if await edit.count() == 0:
                    raise RuntimeError("no IPM edit button found")
                await edit.first.click(timeout=20000)
                await self.wait_for_mask_clear()

                # Set the new IPM code and date.
                code_field = record_frame.locator(code_sel)
                if await code_field.count() == 0:
                    raise RuntimeError("no IPM code field found")
                await code_field.first.fill(new_ipm_code)

                date_field = record_frame.locator(date_sel)
                if await date_field.count() == 0:
                    raise RuntimeError("no IPM date field found")
                await date_field.first.fill(new_ipm_date)

                # Save.
                save = record_frame.locator(save_sel)
                if await save.count() == 0:
                    raise RuntimeError("no IPM save button found")
                await save.first.click(timeout=20000)
                await self.wait_for_mask_clear()

                result["Status"] = "OK"
                done += 1
                print(f"    OK - {asset} updated")

            except Exception as exc:
                failed += 1
                result["Error Message"] = f"{type(exc).__name__}: {exc}"
                print(f"    FAILED - {asset}: {result['Error Message'][:200]}")
                # Try to cancel any open edit so the next asset starts clean.
                try:
                    cancel = record_frame.locator(cancel_sel)
                    if await cancel.count() > 0:
                        await cancel.first.click()
                except Exception:
                    pass

            results.append(result)

        write_ipm_results(results, output_path)

        summary = {
            "total": total,
            "done": done,
            "failed": failed,
            "output": str(output_path),
            "results": results,
        }
        print(f"IPM change complete: {done} OK, {failed} FAILED of {total} "
              f"-> {output_path}")
        return summary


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


async def process_ipm_changes(input_path: str, output_path: str,
                              cdp_endpoint: Optional[str] = None,
                              environment: str = DEFAULT_ENVIRONMENT,
                              tenant: Optional[str] = None,
                              username: Optional[str] = None,
                              password: Optional[str] = None
                              ) -> Dict[str, Any]:
    """Create an EAMExporter and run :meth:`EAMExporter.change_ipm_schedules`.

    Connects to the shared Chromium over CDP when ``cdp_endpoint`` is given
    (the browser keeps running on exit - only the connection is dropped);
    otherwise a browser is launched for this run and closed when done.
    Credentials fall back to the EAM_USERNAME / EAM_PASSWORD env vars.
    """
    username = username or os.environ.get("EAM_USERNAME")
    password = password or os.environ.get("EAM_PASSWORD")

    env_cfg = get_environment_config(environment=environment, tenant=tenant)
    async with EAMExporter(
        env_cfg["base_url"], headless=False,
        cdp_endpoint=cdp_endpoint, environment=environment, tenant=tenant,
    ) as exporter:
        return await exporter.change_ipm_schedules(input_path, output_path,
                                                   username, password)


async def main():
    parser = argparse.ArgumentParser(description="Export EAM Work Orders and Assets to XLSX")
    parser.add_argument("--base-url", default="https://se2.eam.hxgnsmartcloud.com", help="EAM base URL")
    parser.add_argument("--environment", "--env", dest="environment", default=DEFAULT_ENVIRONMENT,
                        choices=sorted(EAM_ENVIRONMENTS),
                        help="EAM environment (TST or PRD) - selects the tenant code")
    parser.add_argument("--tenant", help="Override the tenant code for the chosen environment")
    parser.add_argument("--username", help="SSO username (email)")
    parser.add_argument("--password", help="SSO password")
    parser.add_argument("--include-workorders", action="store_true", help="Export Work Orders")
    parser.add_argument("--include-assets", action="store_true", help="Export Assets")
    parser.add_argument("--output", default="eam_export.xlsx", help="Output XLSX file path")
    parser.add_argument("--max-records", type=int, default=0, help="Max records per dataset (0 = all)")
    parser.add_argument("--headless", action="store_true", help="Run browser headless")
    parser.add_argument("--use-download", action="store_true", help="Use download-based export (click export button) instead of pagination")
    parser.add_argument("--cdp-endpoint", help="Connect to existing browser via CDP (e.g., http://localhost:9222)")
    
    args = parser.parse_args()
    
    if not args.include_workorders and not args.include_assets:
        print("Error: Must specify at least --include-workorders or --include-assets")
        sys.exit(1)
    
    # Get credentials (not needed if using CDP endpoint with existing session)
    username = args.username or os.environ.get("EAM_USERNAME")
    password = args.password or os.environ.get("EAM_PASSWORD")
    
    if not args.cdp_endpoint and (not username or not password):
        print("Error: Username and password required (unless using --cdp-endpoint). Use --username/--password or set EAM_USERNAME/EAM_PASSWORD env vars")
        sys.exit(1)
    
    async with EAMExporter(args.base_url, headless=args.headless, cdp_endpoint=args.cdp_endpoint,
                           environment=args.environment, tenant=args.tenant) as exporter:
        if not args.cdp_endpoint:
            await exporter.login_sso(username, password)
        else:
            print("Using existing browser session (CDP)...")
        
        work_orders = []
        assets = []
        
        if args.include_workorders:
            if args.use_download:
                # Use the download-based export (clicks export button)
                wo_output = str(Path(args.output).with_name(
                    Path(args.output).stem + '_workorders.xlsx'))
                await exporter.export_work_orders_via_download(wo_output)
                # Read the downloaded file, translating EAM headers to internal names
                work_orders = read_eam_xlsx(
                    wo_output, EAM_WO_HEADER_MAP,
                    known_fields=set(WorkOrderRecord().__annotations__))
            else:
                work_orders = await exporter.export_work_orders(args.max_records)

        if args.include_assets:
            if args.use_download:
                asset_output = str(Path(args.output).with_name(
                    Path(args.output).stem + '_assets.xlsx'))
                await exporter.export_assets_via_download(asset_output)
                assets = read_eam_xlsx(
                    asset_output, EAM_ASSET_HEADER_MAP,
                    known_fields=set(AssetRecord().__annotations__))
            else:
                assets = await exporter.export_assets(args.max_records)

        if work_orders or assets:
            write_xlsx(work_orders, assets, args.output)
            print(f"\nDone! Exported {len(work_orders)} work orders and {len(assets)} assets")


if __name__ == "__main__":
    asyncio.run(main())