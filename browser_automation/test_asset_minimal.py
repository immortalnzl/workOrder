#!/usr/bin/env python3
"""
Create a test asset in EAM - minimal version to test validation.
Click Assets -> Add -> Fill equipmentno only -> Save -> Check errors.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"


async def wait_for_osobja_frame(page, timeout_ms=120000):
    waited = 0
    while waited < timeout_ms:
        for f in page.frames:
            if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                return f
        await page.wait_for_timeout(2000)
        waited += 2000
    return None


async def main():
    asset_tag = sys.argv[1] if len(sys.argv) > 1 else "TEST-AUTO-002"

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. URL: {page.url}")
        await page.wait_for_timeout(3000)

        # Click Assets tab
        print("Clicking Assets tab...")
        assets_tab = page.get_by_role("tab", name="Assets")
        await assets_tab.first.click(timeout=15000, force=True)
        await page.wait_for_timeout(8000)

        # Wait for OSOBJA frame
        osobja_frame = await wait_for_osobja_frame(page)
        if not osobja_frame:
            print("FAILED: OSOBJA frame not found")
            await browser.close()
            return
        print(f"OSOBJA frame found")

        # Click Add
        print("Clicking Add/New Record...")
        await osobja_frame.evaluate("""() => {
            const btn = document.querySelector('a.uft-id-newrec');
            if (btn) { btn.click(); return true; }
            return false;
        }""")
        await page.wait_for_timeout(8000)

        # Fill equipmentno only
        print("Filling equipmentno...")
        fill_js = f"""() => {{
            const eqField = document.querySelector("input[name='equipmentno']");
            if (eqField && !eqField.readOnly) {{
                eqField.value = {json.dumps(asset_tag)};
                eqField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                return {{ success: true, value: eqField.value }};
            }}
            return {{ success: false, reason: 'field not found or readonly' }};
        }}"""
        fill_result = await osobja_frame.evaluate(fill_js)
        print(f"Fill result: {fill_result}")

        # Click Save
        print("Clicking Save...")
        save_result = await osobja_frame.evaluate("""() => {
            const btn = document.querySelector('a.uft-id-saverec');
            if (btn) { btn.click(); return true; }
            return false;
        }""")
        print(f"Save result: {save_result}")
        await page.wait_for_timeout(8000)

        # Check for error messages
        content = await osobja_frame.content()
        import re

        # Look for error messages
        error_patterns = [
            r'x-form-invalid-msg[^>]*>([^<]*)</',
            r'x-form-error[^>]*>([^<]*)</',
        ]
        for pattern in error_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            if matches:
                print(f"Error messages: {matches[:10]}")

        # Check field values
        fields = re.findall(r"name='([^']+)'[^>]*value='([^']*)'", content)
        if fields:
            print("Fields with values:")
            for name, val in fields:
                if val.strip():
                    print(f"  {name} = '{val}'")
        else:
            print("No fields with values")

        # Check for validation styling
        if "x-form-invalid" in content or "invalidCls" in content:
            print("*** Form has invalid state ***")

        # Check pagetitle
        title_match = re.search(r'class="pagetitle"[^>]*>([^<]*)<', content)
        if title_match:
            print(f"Page header: {title_match.group(1)}")

        await browser.close()


asyncio.run(main())
