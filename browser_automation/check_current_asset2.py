#!/usr/bin/env python3
"""
Check current asset record details and IPM schedules.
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

        # Find OSOBJA frame
        osobja_frame = None
        for f in page.frames:
            if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                osobja_frame = f
                break

        if osobja_frame:
            content = await osobja_frame.content()

            # Find equipmentno
            eq_match = re.search(r"name='equipmentno'[^>]*value='([^']*)'", content)
            if eq_match:
                print(f"Asset Number: {eq_match.group(1)}")

            # Find equipmentdesc
            desc_match = re.search(r"name='equipmentdesc'[^>]*value='([^']*)'", content)
            if desc_match:
                print(f"Description: {desc_match.group(1)}")

            # Find Equipment Model display value
            model_match = re.search(r"Equipment Model:</span><span class=\"gsFieldValue\">([^<]*)</span>", content)
            if model_match:
                print(f"Equipment Model: {model_match.group(1)}")

            # Check for IPM Schedules tab content
            if "IPM" in content:
                print("\nIPM references found in content")
                # Look for IPM schedule rows
                ipm_rows = re.findall(r"tr.x-grid-row", content)
                print(f"Grid rows in IPM tab: {len(ipm_rows)}")

            # Check all input values
            fields = re.findall(r"name='([^']+)'[^>]*value='([^']*)'", content)
            if fields:
                print("\nFields with values:")
                for name, val in fields:
                    if val.strip():
                        print(f"  {name} = '{val}'")
            else:
                print("\nNo input fields with values")
        else:
            print("OSOBJA frame not found")

        await browser.close()


asyncio.run(main())
