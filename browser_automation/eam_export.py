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
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict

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
    from eam_locators import WO_LOCATORS, ASSET_LOCATORS, COMMON_LOCATORS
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


@dataclass
class AssetRecord:
    asset_id: str = ""
    description: str = ""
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


class EAMExporter:
    def __init__(self, base_url: str, headless: bool = False, cdp_endpoint: Optional[str] = None):
        self.base_url = base_url.rstrip('/')
        self.headless = headless
        self.cdp_endpoint = cdp_endpoint
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self._owns_browser = cdp_endpoint is None  # Only close browser if we created it
        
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
            if self.context.pages:
                self.page = self.context.pages[0]
            else:
                self.page = await self.context.new_page()
            print("Connected to existing browser session!")
        else:
            # Launch new browser
            self.browser = await self.playwright.chromium.launch(headless=self.headless)
            self.context = await self.browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            )
            self.page = await self.context.new_page()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._owns_browser and self.browser:
            await self.browser.close()
        elif not self._owns_browser and self.browser:
            # Just disconnect, don't close the browser
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
    
    async def login_sso(self, username: str, password: str):
        """Handle Microsoft Entra ID SSO login."""
        print("Navigating to EAM login page...")
        # Use the direct login URL from the recording
        login_url = COMMON_LOCATORS["eam_login_url"]
        await self.page.goto(login_url, wait_until='networkidle')
        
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
        await self.page.wait_for_load_state('networkidle')
        print("Login complete!")
    
    async def get_work_order_frame(self) -> Frame:
        """Get the work order list iframe (dynamic name pattern)."""
        await self.page.wait_for_selector(WO_LOCATORS["list_iframe"], timeout=15000)
        frame = self.page.frame_locator(WO_LOCATORS["list_iframe"])
        return frame
    
    async def navigate_to_work_orders(self):
        """Navigate to Work Orders using the recorded workflow."""
        # Always navigate to login URL first to ensure session is valid
        # This redirects to COMMON with a fresh session
        print("Navigating to login URL to establish session...")
        await self.page.goto(COMMON_LOCATORS["eam_login_url"], wait_until='networkidle')
        
        print("Clicking Work Orders tab...")
        await self.page.click(WO_LOCATORS["work_orders_tab"])
        
        # Wait for the iframe to load
        await self.page.wait_for_timeout(3000)
        
        frame = await self.get_work_order_frame()
        
        print("Selecting 'My Work Monitor' from Dataspy dropdown...")
        await frame.get_by_role("combobox", name="Dataspy:").click()
        await frame.get_by_role("option", name="My Work Monitor").click()
        
        print("Clicking refresh button...")
        await frame.locator(WO_LOCATORS["refresh_button"]).click()
        
        # Wait for data to load
        await self.page.wait_for_load_state('networkidle')
        await self.page.wait_for_timeout(2000)
        
        return frame
    
    async def export_work_orders_via_download(self, output_path: str) -> str:
        """Export work orders by clicking the export button and downloading the XLSX."""
        print("\n=== Exporting Work Orders via Download ===")
        
        frame = await self.navigate_to_work_orders()
        
        print("Clicking export button to download XLSX...")
        # Use expect_download to capture the download
        async with self.page.expect_download() as download_info:
            await frame.locator(WO_LOCATORS["export_button"]).click()
        
        download = await download_info.value
        download_path = await download.path()
        
        # Move the downloaded file to the desired output path
        import shutil
        shutil.move(download_path, output_path)
        
        print(f"Work orders exported to: {output_path}")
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
    
    async def export_assets(self, max_records: int = 0) -> List[Dict]:
        """Export all assets from OSOBJA."""
        print("\n=== Exporting Assets ===")
        
        # Navigate to Assets
        asset_url = f"{self.base_url}/web/base/loadmain?SYSTEM_FUNCTION_NAME=OSOBJA"
        await self.page.goto(asset_url, wait_until='networkidle')
        
        frame = await self.get_list_frame()
        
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
                await self.page.wait_for_load_state('networkidle')
                await self.page.wait_for_timeout(1000)
            else:
                print("  No more pages")
                break
        
        print(f"Exported {len(records)} assets")
        return records


def write_xlsx(work_orders: List[Dict], assets: List[Dict], output_path: str):
    """Write work orders and assets to XLSX with formatting."""
    wb = openpyxl.Workbook()
    
    # Work Orders sheet
    if work_orders:
        ws_wo = wb.active
        ws_wo.title = "Work Orders"
        
        # Headers
        wo_headers = list(WorkOrderRecord().__annotations__.keys())
        for col, header in enumerate(wo_headers, 1):
            cell = ws_wo.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
            cell.font = Font(bold=True, color="FFFFFF")
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
        
        # Data
        for row_idx, record in enumerate(work_orders, 2):
            for col_idx, header in enumerate(wo_headers, 1):
                ws_wo.cell(row=row_idx, column=col_idx, value=record.get(header, ""))
        
        # Auto-fit columns
        for col in ws_wo.columns:
            max_length = 0
            column = col[0].column_letter
            for cell in col:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws_wo.column_dimensions[column].width = adjusted_width
    
    # Assets sheet
    if assets:
        if work_orders:
            ws_asset = wb.create_sheet("Assets")
        else:
            ws_asset = wb.active
            ws_asset.title = "Assets"
        
        asset_headers = list(AssetRecord().__annotations__.keys())
        for col, header in enumerate(asset_headers, 1):
            cell = ws_asset.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
        
        for row_idx, record in enumerate(assets, 2):
            for col_idx, header in enumerate(asset_headers, 1):
                ws_asset.cell(row=row_idx, column=col_idx, value=record.get(header, ""))
        
        for col in ws_asset.columns:
            max_length = 0
            column = col[0].column_letter
            for cell in col:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws_asset.column_dimensions[column].width = adjusted_width
    
    wb.save(output_path)
    print(f"\nXLSX saved to: {output_path}")


async def main():
    parser = argparse.ArgumentParser(description="Export EAM Work Orders and Assets to XLSX")
    parser.add_argument("--base-url", default="https://se2.eam.hxgnsmartcloud.com", help="EAM base URL")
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
    
    async with EAMExporter(args.base_url, headless=args.headless, cdp_endpoint=args.cdp_endpoint) as exporter:
        if not args.cdp_endpoint:
            await exporter.login_sso(username, password)
        else:
            print("Using existing browser session (CDP)...")
        
        work_orders = []
        assets = []
        
        if args.include_workorders:
            if args.use_download:
                # Use the download-based export (clicks export button)
                wo_output = args.output.replace('.xlsx', '_workorders.xlsx')
                await exporter.export_work_orders_via_download(wo_output)
                # Read the downloaded file to get records for combined XLSX
                import openpyxl
                wb = openpyxl.load_workbook(wo_output)
                ws = wb.active
                headers = [cell.value for cell in ws[1]]
                for row in ws.iter_rows(min_row=2, values_only=True):
                    work_orders.append(dict(zip(headers, row)))
            else:
                work_orders = await exporter.export_work_orders(args.max_records)
        
        if args.include_assets:
            assets = await exporter.export_assets(args.max_records)
        
        if work_orders or assets:
            write_xlsx(work_orders, assets, args.output)
            print(f"\nDone! Exported {len(work_orders)} work orders and {len(assets)} assets")


if __name__ == "__main__":
    asyncio.run(main())