#!/usr/bin/env python3
"""
Check OSOBJA frame state - is it a list view or record view?
"""
import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. URL: {page.url}")
        await page.wait_for_timeout(3000)

        # Click Assets tab
        assets_tab = page.get_by_role("tab", name="Assets")
        await assets_tab.first.click(timeout=15000, force=True)
        await page.wait_for_timeout(8000)

        # Find OSOBJA frame
        osobja_frame = None
        for f in page.frames:
            if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                osobja_frame = f
                break

        if osobja_frame:
            content = await osobja_frame.content()
            print(f"Frame content length: {len(content)}")

            # Check tab codes
            tabs = re.findall(r"uft-id-tab-([a-z]+)", content)
            print(f"Tab codes: {sorted(set(tabs))}")

            # Check for grid rows
            grid_rows = re.findall(r"tr.x-grid-row", content)
            print(f"Grid rows in HTML: {len(grid_rows)}")

            # Check for "-NOT APPLICABLE" rows
            not_applicable = content.count("-NOT APPLICABLE")
            print(f"-NOT APPLICABLE rows: {not_applicable}")

            # Check for asset codes (look for typical asset patterns)
            asset_codes = re.findall(r"[A-Z]{2,4}-\d{3,6}[A-Z]?", content)
            if asset_codes:
                print(f"Possible asset codes: {sorted(set(asset_codes))[:20]}")

            # Check for pagetitle
            title_match = re.search(r'class="pagetitle"[^>]*>([^<]*)<', content)
            if title_match:
                print(f"Page header: {title_match.group(1)}")

            # Check if this is list view or record view
            if "readonlygrid-" in content:
                print("Has readonlygrid - list view")
            else:
                print("No readonlygrid - might be record view or empty")

            # Look for expand buttons
            if "uft-id-collapseleft" in content:
                print("Has Expand Left button - record panel is open")
            if "uft-id-collapseright" in content:
                print("Has Expand Right button - record panel is closed")
        else:
            print("OSOBJA frame not found")

        await browser.close()


asyncio.run(main())
