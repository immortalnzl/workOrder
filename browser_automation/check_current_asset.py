#!/usr/bin/env python3
"""
Find current asset number and check available models.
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

            # Find equipmentno value
            eq_match = re.search(r"name='equipmentno'[^>]*value='([^']*)'", content)
            if eq_match:
                print(f"Current Asset Number: {eq_match.group(1)}")

            # Find equipmentdesc value
            desc_match = re.search(r"name='equipmentdesc'[^>]*value='([^']*)'", content)
            if desc_match:
                print(f"Equipment Description: {desc_match.group(1)}")

            # Find Equipment Model value from display
            model_match = re.search(r"Equipment Model:</span><span class=\"gsFieldValue\">([^<]*)</span>", content)
            if model_match:
                print(f"Equipment Model (display): {model_match.group(1)}")

            # Look for model lookup values in the page
            # Check for model field input
            model_input = re.search(r"name='model'[^>]*value='([^']*)'", content)
            if model_input:
                print(f"Model input value: {model_input.group(1)}")

            # Look for any LovField (lookup) values
            lov_fields = re.findall(r"name='([^']+)'[^>]*class=\"[^\"]*lovfield[^\"]*\"[^>]*value='([^']*)'", content)
            for name, val in lov_fields:
                if val.strip():
                    print(f"LOV field {name} = '{val}'")
        else:
            print("OSOBJA frame not found")

        await browser.close()


asyncio.run(main())
