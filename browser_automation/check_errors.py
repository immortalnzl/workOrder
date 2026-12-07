#!/usr/bin/env python3
"""
Check for validation/error messages on the current EAM page.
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

            # Search for error/validation messages
            patterns = [
                r'x-form-invalid-msg[^>]*>([^<]*)</',
                r'x-form-error[^>]*>([^<]*)</',
                r'data-qtip="([^"]*error[^"]*)"',
                r'data-qtip="([^"]*required[^"]*)"',
                r'data-qtip="([^"]*model[^"]*)"',
                r'fieldLabel[^>]*>([^<]*required[^<]*)</',
                r'msgTarget[^>]*>',
                r'invalidCls[^>]*>',
            ]

            for pattern in patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                if matches:
                    print(f"Pattern '{pattern}': {matches[:10]}")

            # Also look for any text near "required", "model", "error"
            for keyword in ["required", "model", "error", "invalid", "must", "select"]:
                matches = re.findall(rf'.{{0,50}}{keyword}.{{0,50}}', content, re.IGNORECASE)
                if matches:
                    print(f"\nContext around '{keyword}':")
                    for m in matches[:5]:
                        print(f"  ...{m}...")

            # Check all input field values
            print("\n--- All input fields with values ---")
            fields = re.findall(r"name='([^']+)'[^>]*value='([^']*)'", content)
            for name, val in fields:
                if val.strip():
                    print(f"  {name} = '{val}'")

            # Check all uft-id buttons
            uft_ids = re.findall(r"uft-id-(\w+)", content)
            if uft_ids:
                print(f"\n--- uft-ids on page: {sorted(set(uft_ids))}")
        else:
            print("OSOBJA frame not found")

        await browser.close()


asyncio.run(main())
