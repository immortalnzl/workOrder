#!/usr/bin/env python3
"""
EAM Export Script - Thin Facade
===============================
Thin facade that composes the new service classes for EAM automation.
This file is kept for backwards compatibility.
"""

import asyncio
import argparse
import sys
import os
from pathlib import Path
from typing import List, Dict, Any, Optional

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

try:
    from playwright.async_api import async_playwright, Page, Frame, BrowserContext
except ImportError:
    print("Playwright not installed. Run: pip install playwright && playwright install chromium")
    sys.exit(1)

# Import new service classes
from browser_automation.auth import EAMAuth
from browser_automation.navigator import EAMNavigator
from browser_automation.exporter import EAMExporter
from browser_automation.ipm_changer import IPMChanger, process_ipm_changes
from browser_automation.xlsx import (
    read_eam_xlsx,
    read_ipm_input,
    write_xlsx,
    write_ipm_results,
    WorkOrderRecord,
    AssetRecord,
    EAM_WO_HEADER_MAP,
    EAM_ASSET_HEADER_MAP,
    EAM_OUTPUT_HEADERS,
)

# Import locators
try:
    from browser_automation.eam_locators import (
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


class EAMExportFacade:
    """Thin facade that composes the new service classes."""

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
        self.browser = None
        self.playwright = None
        self._owns_browser = cdp_endpoint is None

        # Optional credentials
        self.username: Optional[str] = None
        self.password: Optional[str] = None

        # Service instances (lazy initialized)
        self._auth: Optional[EAMAuth] = None
        self._navigator: Optional[EAMNavigator] = None
        self._exporter: Optional[EAMExporter] = None
        self._ipm_changer: Optional[IPMChanger] = None

    @property
    def auth(self) -> EAMAuth:
        if self._auth is None:
            self._auth = EAMAuth(self.page, self.login_url, self.base_url)
        return self._auth

    @property
    def navigator(self) -> EAMNavigator:
        if self._navigator is None:
            self._navigator = EAMNavigator(self.page, self.context, self.base_url, self.auth)
        return self._navigator

    @property
    def exporter(self) -> EAMExporter:
        if self._exporter is None:
            self._exporter = EAMExporter(self.page, self.auth, self.navigator)
        return self._exporter

    @property
    def ipm_changer(self) -> IPMChanger:
        if self._ipm_changer is None:
            self._ipm_changer = IPMChanger(self.page, self.auth, self.navigator)
        return self._ipm_changer

    async def __aenter__(self):
        self.playwright = await async_playwright().start()

        if self.cdp_endpoint:
            # Connect to existing browser via CDP
            print(f"Connecting to existing browser at {self.cdp_endpoint}...")
            self.browser = await self.playwright.chromium.connect_over_cdp(self.cdp_endpoint)
            if self.browser.contexts:
                self.context = self.browser.contexts[0]
            else:
                self.context = await self.browser.new_context(
                    viewport={'width': 1920, 'height': 1080},
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                )
            # Reuse an existing tab - never open a new one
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
        """Return an existing tab to drive, preferring one already on EAM."""
        from urllib.parse import urlparse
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
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    # Delegate to auth service
    async def login_sso(self, username: str, password: str):
        await self.auth.login_sso(username, password)

    async def ensure_signed_in(self, username: Optional[str] = None,
                               password: Optional[str] = None) -> bool:
        return await self.auth.ensure_signed_in(username, password)

    async def wait_for_network_idle(self, timeout_ms: int = 15000) -> None:
        await self.auth.wait_for_network_idle(timeout_ms)

    async def wait_for_mask_clear(self, timeout_ms: int = 60000) -> None:
        await self.auth.wait_for_mask_clear(timeout_ms)

    async def goto_eam_shell(self, username: Optional[str] = None,
                             password: Optional[str] = None):
        await self.auth.goto_eam_shell(username, password)

    # Delegate to navigator service
    async def get_frame_by_sfn(self, sfn: str, timeout_ms: int = 30000) -> Frame:
        return await self.navigator.get_frame_by_sfn(sfn, timeout_ms)

    async def get_work_order_frame(self) -> Frame:
        return await self.navigator.get_work_order_frame()

    async def get_list_frame(self) -> Frame:
        return await self.navigator.get_work_order_frame()

    async def reveal_grid_toolbar(self, frame) -> None:
        await self.navigator.reveal_grid_toolbar(frame)

    async def wait_for_tab(self, tab_name: str, timeout_ms: int = 60000):
        return await self.navigator.wait_for_tab(tab_name, timeout_ms)

    async def click_tab(self, tab_name: str, timeout_ms: int = 60000):
        return await self.navigator.click_tab(tab_name, timeout_ms)

    async def navigate_to_work_orders(self):
        return await self.navigator.navigate_to_work_orders()

    async def navigate_to_assets(self):
        return await self.navigator.navigate_to_assets()

    async def open_asset_record(self, asset_code: Optional[str] = None,
                                frame=None) -> Frame:
        return await self.navigator.open_asset_record(asset_code, frame)

    async def open_asset_record_tab(self, frame, tab_code: str,
                                    timeout_ms: int = 30000) -> None:
        await self.navigator.open_asset_record_tab(frame, tab_code, timeout_ms)

    # Delegate to exporter service
    async def export_work_orders_via_download(self, output_path: str) -> str:
        return await self.exporter.export_work_orders_via_download(output_path)

    async def export_work_orders(self, max_records: int = 0) -> List[Dict]:
        return await self.exporter.export_work_orders(max_records)

    async def export_assets_via_download(self, output_path: str) -> str:
        return await self.exporter.export_assets_via_download(output_path)

    async def export_assets(self, max_records: int = 0) -> List[Dict]:
        return await self.exporter.export_assets(max_records)

    # Delegate to ipm_changer service
    async def change_ipm_schedules(self, input_path: str, output_path: str,
                                   username: Optional[str] = None,
                                   password: Optional[str] = None
                                   ) -> Dict[str, Any]:
        return await self.ipm_changer.change_ipm_schedules(input_path, output_path, username, password)


# Backwards-compatible function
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

    # Get credentials
    username = args.username or os.environ.get("EAM_USERNAME")
    password = args.password or os.environ.get("EAM_PASSWORD")

    if not args.cdp_endpoint and (not username or not password):
        print("Error: Username and password required (unless using --cdp-endpoint). Use --username/--password or set EAM_USERNAME/EAM_PASSWORD env vars")
        sys.exit(1)

    async with EAMExportFacade(args.base_url, headless=args.headless, cdp_endpoint=args.cdp_endpoint,
                               environment=args.environment, tenant=args.tenant) as exporter:
        if not args.cdp_endpoint:
            await exporter.login_sso(username, password)
        else:
            print("Using existing browser session (CDP)...")

        work_orders = []
        assets = []

        if args.include_workorders:
            if args.use_download:
                wo_output = str(Path(args.output).with_name(
                    Path(args.output).stem + '_workorders.xlsx'))
                await exporter.export_work_orders_via_download(wo_output)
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


# ============================================================
# Backwards-Compatible Functions
# ============================================================

async def process_ipm_changes(input_path: str, output_path: str,
                              cdp_endpoint: Optional[str] = None,
                              environment: str = DEFAULT_ENVIRONMENT,
                              tenant: Optional[str] = None,
                              username: Optional[str] = None,
                              password: Optional[str] = None
                              ) -> Dict[str, Any]:
    """Create service instances and run IPM schedule changes.

    Connects to the shared Chromium over CDP when ``cdp_endpoint`` is given
    (the browser keeps running on exit - only the connection is dropped);
    otherwise a browser is launched for this run and closed when done.
    Credentials fall back to the EAM_USERNAME / EAM_PASSWORD env vars.
    """
    from playwright.async_api import async_playwright
    from ipm_changer import IPMChanger
    from navigator import EAMNavigator
    from auth import EAMAuth
    from eam_locators import get_environment_config

    username = username or os.environ.get("EAM_USERNAME")
    password = password or os.environ.get("EAM_PASSWORD")

    env_cfg = get_environment_config(environment=environment, tenant=tenant)

    playwright = await async_playwright().start()
    try:
        if cdp_endpoint:
            browser = await playwright.chromium.connect_over_cdp(cdp_endpoint)
            context = browser.contexts[0] if browser.contexts else await browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            )
            # Reuse existing tab
            pages = context.pages
            if pages:
                from urllib.parse import urlparse
                host = urlparse(env_cfg["base_url"]).netloc
                page = None
                for pg in pages:
                    if host and host in (pg.url or ''):
                        page = pg
                        break
                if page is None:
                    page = pages[0]
            else:
                page = await context.new_page()
        else:
            browser = await playwright.chromium.launch(headless=False)
            context = await browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            )
            page = await context.new_page()

        auth = EAMAuth(page, env_cfg["login_url"], env_cfg["base_url"])
        auth.username = username
        auth.password = password

        navigator = EAMNavigator(page, context, env_cfg["base_url"], auth)
        navigator.environment = env_cfg["environment"]
        navigator.tenant = env_cfg["tenant"]

        ipm_changer = IPMChanger(page, auth, navigator)

        if not await auth.ensure_signed_in(username, password):
            raise RuntimeError(
                "No EAM session and no credentials available - "
                "sign in to EAM first."
            )

        return await ipm_changer.change_ipm_schedules(input_path, output_path, username, password)
    finally:
        if not cdp_endpoint and browser:
            await browser.close()
        await playwright.stop()


if __name__ == "__main__":
    asyncio.run(main())
