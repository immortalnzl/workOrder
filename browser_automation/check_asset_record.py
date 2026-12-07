#!/usr/bin/env python3
"""
Check current asset record - what asset number is displayed?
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

        # Find OSOBJA frame
        osobja_frame = None
        for f in page.frames:
            if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                osobja_frame = f
                break

        if osobja_frame:
            content = await osobja_frame.content()

            # Look for equipmentno value
            import re
            # Check input field values
            eq_match = re.search(r"name='equipmentno'[^>]*value='([^']*)'", content)
            if eq_match:
                print(f"Equipment Number: {eq_match.group(1)}")

            # Check equipmentdesc
            desc_match = re.search(r"name='equipmentdesc'[^>]*value='([^']*)'", content)
            if desc_match:
                print(f"Equipment Description: {desc_match.group(1)}")

            # Check serialnumber
            sn_match = re.search(r"name='serialnumber'[^>]*value='([^']*)'", content)
            if sn_match:
                print(f"Serial Number: {sn_match.group(1)}")

            # Check organization
            org_match = re.search(r"name='organization'[^>]*value='([^']*)'", content)
            if org_match:
                print(f"Organization: {org_match.group(1)}")

            # Check class (Description Code)
            class_match = re.search(r"name='class'[^>]*value='([^']*)'", content)
            if class_match:
                print(f"Description Code (class): {class_match.group(1)}")

            # Look for any error messages
            if "error" in content.lower() or "invalid" in content.lower() or "required" in content.lower():
                print("\n*** Possible error messages detected in content ***")

            # Check for validation messages
            import re
            msgs = re.findall(r'x-form-invalid-msg[^>]*>([^<]*)</', content)
            if msgs:
                print(f"Validation messages: {msgs}")

            # Look for the record title
            title_match = re.search(r'class="pagetitle"[^>]*>([^<]*)<', content)
            if title_match:
                print(f"Page title: {title_match.group(1)}")
        else:
            print("OSOBJA frame not found")

        await browser.close()


asyncio.run(main())
