#!/usr/bin/env python3>
"""
Navigate to asset list view and find assets with IPM schedules.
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
        print("Clicking Assets tab...")
        assets_tab = page.get_by_role("tab", name="Assets")
        await assets_tab.first.click(timeout=15000, force=True)
        await page.wait_for_timeout(8000)

        # Find OSOBJA frame
        osobja_frame = None
        for f in page.frames:
            if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                osobja_frame = f
                break

        if not osobja_frame:
            print("OSOBJA frame not found")
            await browser.close()
            return

        # Check current view - look for grid rows
        content = await osobja_frame.content()
        grid_rows = re.findall(r"tr.x-grid-row", content)
        print(f"Grid rows: {len(grid_rows)}")

        # If we're on a record view (no grid), click Expand Right to see list
        if len(grid_rows) == 0:
            print("Currently on record view, clicking Expand Right to see list...")
            expand_right = osobja_frame.locator("a.uft-id-collapseright").first
            er_cnt = await expand_right.count()
            print(f"Expand Right count: {er_cnt}")
            if er_cnt > 0:
                await expand_right.first.click(timeout=15000, force=True)
                await page.wait_for_timeout(8000)
                content = await osobja_frame.content()
                grid_rows = re.findall(r"tr.x-grid-row", content)
                print(f"Grid rows after Expand Right: {len(grid_rows)}")

        # List assets
        if len(grid_rows) > 0:
            print("\nAsset list:")
            for i in range(min(len(grid_rows), 15)):
                cells = osobja_frame.locator("tr.x-grid-row").nth(i).locator("td.x-grid-cell")
                cc = await cells.count()
                if cc > 0:
                    cell_values = []
                    for j in range(min(cc, 5)):
                        val = await cells.nth(j).inner_text()
                        cell_values.append(val.strip()[:40])
                    print(f"  Row {i}: {cell_values}")
        else:
            print("No asset grid rows found - might be empty list or different view")

        await browser.close()


asyncio.run(main())
