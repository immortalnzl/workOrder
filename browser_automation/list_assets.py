#!/usr/bin/env python3
"""
Find existing assets in EAM and check which ones have IPM schedules.
Navigate to Assets tab, list assets, open a few records to check IPM schedules.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"


async def wait_for_osobja_frame(page, timeout_ms=120000):
    waited = 0
    while waited < timeout_ms:
        for f in page.frames:
            if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                return f
        await page.wait_for_timeout(2000)
        waited += 2000
    return None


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

        # Wait for OSOBJA frame
        osobja_frame = await wait_for_osobja_frame(page)
        if not osobja_frame:
            print("FAILED: OSOBJA frame not found")
            await browser.close()
            return
        print(f"OSOBJA frame found")

        # Get asset grid rows
        await page.wait_for_timeout(3000)
        grid_rows = osobja_frame.locator("tr.x-grid-row")
        nrows = await grid_rows.count()
        print(f"Asset grid rows: {nrows}")

        # List first 10 assets
        for i in range(min(nrows, 10)):
            cells = grid_rows.nth(i).locator("td.x-grid-cell")
            cc = await cells.count()
            if cc > 0:
                cells_data = []
                for j in range(min(cc, 5)):
                    cell_text = await cells.nth(j).inner_text()
                    cells_data.append(cell_text.strip()[:40])
                print(f"  Row {i}: {cells_data}")

        await browser.close()


asyncio.run(main())
