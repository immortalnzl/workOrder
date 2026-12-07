#!/usr/bin/env python3
"""
Check asset list - try running filter to see all assets.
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

        if not osobja_frame:
            print("OSOBJA frame not found")
            await browser.close()
            return

        # Click Expand Right to see list
        expand_right = osobja_frame.locator("a.uft-id-collapseright").first
        if await expand_right.count() > 0:
            await expand_right.first.click(timeout=15000, force=True)
            await page.wait_for_timeout(5000)

        # Click Run Filter
        run_filter = osobja_frame.locator("a.uft-id-runfilter").first
        rf_cnt = await run_filter.count()
        print(f"Run Filter count: {rf_cnt}")
        if rf_cnt > 0:
            await run_filter.first.click(timeout=15000, force=True)
            await page.wait_for_timeout(5000)
            print("Clicked Run Filter")

        # Check grid rows
        content = await osobja_frame.content()
        grid_rows = re.findall(r"tr.x-grid-row", content)
        print(f"Grid rows after filter: {len(grid_rows)}")

        if len(grid_rows) > 0:
            for i in range(min(len(grid_rows), 10)):
                cells = osobja_frame.locator("tr.x-grid-row").nth(i).locator("td.x-grid-cell")
                cc = await cells.count()
                if cc > 0:
                    cell_values = []
                    for j in range(min(cc, 6)):
                        val = await cells.nth(j).inner_text()
                        cell_values.append(val.strip()[:30])
                    print(f"  Row {i}: {cell_values}")

        await browser.close()


asyncio.run(main())
