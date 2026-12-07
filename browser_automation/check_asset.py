#!/usr/bin/env python3
"""
Check if TEST-AUTO-001 asset exists in EAM by searching the Assets grid.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"


async def wait_for_osobja_frame(page, timeout_ms=60000):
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
        assets_tab = page.get_by_role("tab", name="Assets")
        cnt = await assets_tab.count()
        print(f"Assets tab count: {cnt}")
        if cnt > 0:
            await assets_tab.first.click(timeout=15000, force=True)
            await page.wait_for_timeout(8000)

            # Wait for OSOBJA frame
            osobja_frame = await wait_for_osobja_frame(page)
            if osobja_frame:
                print(f"OSOBJA frame: {osobja_frame.url[:80]}...")

                # Check grid rows for TEST-AUTO-001
                await page.wait_for_timeout(3000)

                # Look for the asset tag in all frames
                for f in page.frames:
                    content = await f.content()
                    if "TEST-AUTO-001" in content:
                        print(f"FOUND TEST-AUTO-001 in frame: {f.url[:80]}...")
                        # Count occurrences
                        count = content.count("TEST-AUTO-001")
                        print(f"  Occurrences: {count}")

                # Also check grid rows specifically
                grid_rows = osobja_frame.locator("tr.x-grid-row")
                nrows = await grid_rows.count()
                print(f"Grid rows in OSOBJA frame: {nrows}")
                for i in range(min(nrows, 20)):
                    cells = grid_rows.nth(i).locator("td.x-grid-cell")
                    cc = await cells.count()
                    if cc > 0:
                        first_cell = await cells.nth(0).inner_text()
                        print(f"  Row {i}: {first_cell.strip()[:50]}")
            else:
                print("OSOBJA frame not found")

        await browser.close()


asyncio.run(main())
