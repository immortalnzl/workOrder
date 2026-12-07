#!/usr/bin/env python3
"""
Dump full OSOBJA frame HTML to understand current state.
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
            print(f"Frame content length: {len(content)}")

            # Check for key elements
            import re

            # Check for input fields
            inputs = re.findall(r"<input[^>]*name='([^']+)'[^>]*>", content)
            print(f"\nInput fields found: {len(inputs)}")
            for name in inputs[:30]:
                print(f"  - {name}")

            # Check for buttons
            buttons = re.findall(r"uft-id-(\w+)", content)
            if buttons:
                print(f"\nuft-ids: {sorted(set(buttons))}")

            # Check for any form values
            fields = re.findall(r"name='([^']+)'[^>]*value='([^']*)'", content)
            if fields:
                print(f"\nFields with values:")
                for name, val in fields:
                    if val.strip():
                        print(f"  {name} = '{val}'")
            else:
                print("\nNo fields with values found")

            # Check if this is a new record or existing
            if "NOT APPLICABLE" in content:
                print("\n*** Page shows '-NOT APPLICABLE' - this is a placeholder/empty record ***")

            # Check page title
            title_match = re.search(r'<title>([^<]*)</title>', content)
            if title_match:
                print(f"\nPage title: {title_match.group(1)}")

            # Check for pagetitle
            pagetitle_match = re.search(r'class="pagetitle"[^>]*>([^<]*)<', content)
            if pagetitle_match:
                print(f"Page header: {pagetitle_match.group(1)}")

            # Save full HTML for inspection
            from pathlib import Path
            out = Path("/home/kasm-user/Documents/workOrder/eam_mapping/screens/current_osobja_frame.html")
            out.write_text(content, encoding="utf-8")
            print(f"\nFull HTML saved to: {out}")
        else:
            print("OSOBJA frame not found")

        await browser.close()


asyncio.run(main())
