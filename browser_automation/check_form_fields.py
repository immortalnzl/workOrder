#!/usr/bin/env python3
"""
Examine the actual HTML structure of form fields in OSOBJA frame.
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

        if osobja_frame:
            content = await osobja_frame.content()

            # Save full HTML for inspection
            from pathlib import Path
            Path("/home/kasm-user/Documents/workOrder/eam_mapping/screens/current_osobja_full.html").write_text(content, encoding="utf-8")
            print(f"Full HTML saved ({len(content)} bytes)")

            # Look for input fields with various patterns
            print("\n=== Searching for input fields ===")

            # Pattern 1: input[name='...']
            inputs1 = re.findall(r"<input[^>]*name='([^']+)'", content)
            print(f"input[name='...']: {inputs1[:20]}")

            # Pattern 2: input id='...'
            inputs2 = re.findall(r"<input[^>]*id='([^']+)'", content)
            print(f"input[id='...']: {inputs2[:20]}")

            # Pattern 3: Any input tag
            inputs3 = re.findall(r"<input[^>]*>", content)
            print(f"Total input tags: {len(inputs3)}")
            for inp in inputs3[:10]:
                print(f"  {inp[:150]}")

            # Look for equipmentno specifically
            if "equipmentno" in content:
                print("\n*** 'equipmentno' found in content ***")
                # Find context around it
                idx = content.find("equipmentno")
                print(f"Context: ...{content[max(0,idx-100):idx+100]}...")

            # Look for form fields
            if "x-form-field" in content:
                print("\n*** 'x-form-field' found ***")
                form_fields = re.findall(r'<input[^>]*class="[^"]*x-form-field[^"]*"[^>]*>', content)
                print(f"x-form-field inputs: {len(form_fields)}")
                for f in form_fields[:5]:
                    print(f"  {f[:150]}")

            # Check for record code field
            if "recordCode" in content:
                print("\n*** 'recordCode' found ***")
                rc_match = re.search(r'recordCode[^>]*>([^<]*)<', content)
                if rc_match:
                    print(f"Record code: {rc_match.group(1)}")

            # Check for asset number display
            asset_match = re.search(r'Asset Number[^>]*>([^<]*)<', content)
            if asset_match:
                print(f"Asset Number label: {asset_match.group(1)}")

            # Look for any text that looks like an asset code
            asset_codes = re.findall(r'\bCT\d{5}[A-Z]?\b|\bT\d{5}\b', content)
            if asset_codes:
                print(f"Asset codes found: {sorted(set(asset_codes))[:10]}")
        else:
            print("OSOBJA frame not found")

        await browser.close()


asyncio.run(main())
