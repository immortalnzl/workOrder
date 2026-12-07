#!/usr/bin/env python3
"""
Check current EAM state - what screen/frame we're on and if TEST-AUTO-001 exists.
"""
import asyncio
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

        # Dump all frames
        for i, f in enumerate(page.frames):
            content = await f.content()
            print(f"\n=== Frame {i}: {f.url[:100]}...")
            print(f"  Content length: {len(content)}")
            if "TEST-AUTO-001" in content:
                print(f"  *** FOUND TEST-AUTO-001 ***")
            # Check for tab codes
            import re
            tabs = re.findall(r"uft-id-tab-([a-z]+)", content)
            if tabs:
                print(f"  Tab codes: {sorted(set(tabs))}")
            # Check for grid rows
            grid_count = content.count("readonlygrid-")
            print(f"  Grid containers: {grid_count}")
            # Check for asset grid rows
            rows = content.count("x-grid-row")
            print(f"  Grid rows: {rows}")

        await browser.close()


asyncio.run(main())
