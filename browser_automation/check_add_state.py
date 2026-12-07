#!/usr/bin/env python3
"""
Check what frame/view we're on after clicking Add in Assets.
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

        # Dump all frames
        for i, f in enumerate(page.frames):
            content = await f.content()
            print(f"\n=== Frame {i}: {f.url[:100]}...")
            print(f"  Length: {len(content)}")

            # Check for input fields
            inputs = re.findall(r"name='([^']+)'", content)
            if inputs:
                print(f"  Input fields: {inputs[:20]}")

            # Check for input values
            fields = re.findall(r"name='([^']+)'[^>]*value='([^']*)'", content)
            if fields:
                for name, val in fields:
                    if val.strip():
                        print(f"  {name} = '{val}'")

            # Check for uft-ids
            uft_ids = re.findall(r"uft-id-(\w+)", content)
            if uft_ids:
                print(f"  uft-ids: {sorted(set(uft_ids))}")

            # Check for pagetitle
            title_match = re.search(r'class="pagetitle"[^>]*>([^<]*)<', content)
            if title_match:
                print(f"  Page title: {title_match.group(1)}")

            # Check for grid rows
            grid_count = content.count("readonlygrid-")
            print(f"  Grid containers: {grid_count}")

        await browser.close()


asyncio.run(main())
