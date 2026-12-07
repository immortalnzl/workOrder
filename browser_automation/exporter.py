#!/usr/bin/env python3
"""
EAM Export Orchestration Module
===============================
Handles export orchestration for work orders and assets via download.
"""

from typing import List, Dict
from playwright.async_api import Frame

from browser_automation.eam_locators import (
    WO_LOCATORS,
    ASSET_LOCATORS,
)


class EAMExporter:
    """Handles export orchestration for work orders and assets."""

    def __init__(self, page, auth, navigator):
        self.page = page
        self.auth = auth
        self.navigator = navigator

    async def export_work_orders_via_download(self, output_path: str) -> str:
        """Export work orders by clicking the export button and downloading the XLSX."""
        print("\n=== Exporting Work Orders via Download ===")

        frame = await self.navigator.navigate_to_work_orders()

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
        wo_url = f"{self.navigator.base_url}/web/base/loadmain?SYSTEM_FUNCTION_NAME=WSJOBS"
        await self.page.goto(wo_url, wait_until='networkidle')

        frame = await self.navigator.get_work_order_frame()

        # Wait for listbox to load
        await frame.locator(WO_LOCATORS["listbox"]).wait_for(state='visible', timeout=15000)

        records = await self._paginate_listbox(frame, max_records)
        print(f"Exported {len(records)} work orders")
        return records

    async def _paginate_listbox(self, frame: Frame, max_records: int) -> List[Dict]:
        """Paginate through a listbox and extract records (legacy method)."""
        records = []
        processed = 0

        while True:
            options = frame.locator(WO_LOCATORS["listbox_options"])
            count = await options.count()

            if count == 0:
                print("No options found in work order listbox")
                break

            print(f"Found {count} work order options on current page")

            for i in range(count):
                if max_records and processed >= max_records:
                    break

                option = options.nth(i)
                wo_text = await option.text_content()
                print(f"  Processing {processed + 1}: {wo_text.strip()[:50]}")

                await option.click()
                await self.page.wait_for_timeout(500)

                record = await self._extract_work_order_fields(frame)
                records.append(record)
                processed += 1

            if max_records and processed >= max_records:
                break

            next_btn = frame.locator(WO_LOCATORS["next_page"])
            if await next_btn.count() > 0 and await next_btn.is_enabled():
                print("  Going to next page...")
                await next_btn.click()
                await self.auth.wait_for_network_idle()
                await self.page.wait_for_timeout(1000)
            else:
                print("  No more pages")
                break

        return records

    async def _extract_work_order_fields(self, frame: Frame) -> Dict:
        """Extract work order fields from the record form."""
        fields = {}
        for field_name, selector in WO_LOCATORS["fields"].items():
            try:
                value = await frame.locator(selector).input_value()
                fields[field_name] = value
            except Exception:
                fields[field_name] = ""
        return fields

    async def export_assets_via_download(self, output_path: str) -> str:
        """Export assets by clicking 'Save Grid To Excel' and downloading the XLSX."""
        print("\n=== Exporting Assets via Download ===")

        frame = await self.navigator.navigate_to_assets()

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
        asset_url = f"{self.navigator.base_url}/web/base/loadmain?SYSTEM_FUNCTION_NAME=OSOBJA"
        await self.page.goto(asset_url, wait_until='networkidle')

        frame = await self.navigator.get_frame_by_sfn(ASSET_LOCATORS["sfn"])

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

                record = await self._extract_asset_fields(frame)
                records.append(record)
                processed += 1

            if max_records and processed >= max_records:
                break

            next_btn = frame.locator(ASSET_LOCATORS["next_page"])
            if await next_btn.count() > 0 and await next_btn.is_enabled():
                print("  Going to next page...")
                await next_btn.click()
                await self.auth.wait_for_network_idle()
                await self.page.wait_for_timeout(1000)
            else:
                print("  No more pages")
                break

        print(f"Exported {len(records)} assets")
        return records

    async def _extract_asset_fields(self, frame: Frame) -> Dict:
        """Extract asset fields from the record form."""
        fields = {}
        for field_name, selector in ASSET_LOCATORS["fields"].items():
            try:
                value = await frame.locator(selector).input_value()
                fields[field_name] = value
            except Exception:
                fields[field_name] = ""
        return fields
