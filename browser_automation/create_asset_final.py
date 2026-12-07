#!/usr/bin/env python3
"""
Create a test asset in EAM using direct DOM manipulation.
Uses string concatenation instead of f-strings to avoid JS/Python conflicts.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"


async def get_osobja_frame(page):
    for f in page.frames:
        if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
            return f
    return None


async def main():
    asset_tag = sys.argv[1] if len(sys.argv) > 1 else "CT-TEST-FINAL3"

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. URL: {page.url}")
        await page.wait_for_timeout(3000)

        result = {"asset_tag": asset_tag, "steps": [], "success": False}

        def log_step(msg):
            print(f"  [STEP] {msg}")
            result["steps"].append(msg)

        # Click Assets tab
        log_step("Clicking Assets tab...")
        assets_tab = page.get_by_role("tab", name="Assets")
        await assets_tab.first.click(timeout=15000, force=True)
        await page.wait_for_timeout(8000)

        # Find OSOBJA frame
        osobja_frame = await get_osobja_frame(page)
        if not osobja_frame:
            print("OSOBJA frame not found")
            await browser.close()
            return
        print("OSOBJA frame found")

        # Click Add
        log_step("Clicking Add/New Record...")
        await osobja_frame.evaluate("""() => {
            const btn = document.querySelector('a.uft-id-newrec');
            if (btn) { btn.click(); return true; }
            return false;
        }""")
        await page.wait_for_timeout(8000)

        # Re-find frame after Add
        osobja_frame = await get_osobja_frame(page)
        if not osobja_frame:
            print("OSOBJA frame not found after Add")
            await browser.close()
            return

        # Fill fields using string concatenation (not f-string) to avoid JS/Python conflicts
        log_step("Filling fields...")
        escaped_tag = json.dumps(asset_tag)
        fill_js = (
            "() => {"
            "  const results = {};"
            "  const fields = {"
            "    'equipmentno': " + escaped_tag + ","
            "    'equipmentdesc': 'Test Asset - Auto Created',"
            "    'organization': 'CT',"
            "    'class': 'Clinical Equipment',"
            "    'department': 'CT-CHCSLEEP',"
            "    'serialnumber': 'SN-" + asset_tag + "',"
            "    'model': 'AIRSENSE 10 AUTOSET',"
            "    'manufacturer': 'ResMed',"
            "    'costcode': '440-6400240',"
            "    'location': 'CTCHC-BLDP-GND',"
            "    'room': 'Test Room',"
            "    'ownershiptype': 'Owned'"
            "  };"
            "  for (const [name, value] of Object.entries(fields)) {"
            "    const field = document.querySelector(\"input[name='\" + name + \"']\");"
            "    if (field && !field.readOnly) {"
            "      field.value = value;"
            "      field.dispatchEvent(new Event('input', { bubbles: true }));"
            "      results[name] = 'OK';"
            "    } else {"
            "      results[name] = 'NOT_FOUND_OR_READONLY';"
            "    }"
            "  }"
            "  return results;"
            "}"
        )
        fill_result = await osobja_frame.evaluate(fill_js)
        print(f"Fill: {json.dumps(fill_result)}")

        # Click Save
        log_step("Clicking Save...")
        save_result = await osobja_frame.evaluate("""() => {
            const btn = document.querySelector('a.uft-id-saverec');
            if (btn) { btn.click(); return true; }
            return false;
        }""")
        print(f"Save: {save_result}")
        await page.wait_for_timeout(8000)

        # Verify
        await page.wait_for_timeout(3000)
        osobja_frame2 = await get_osobja_frame(page)
        if osobja_frame2:
            content = await osobja_frame2.content()
            if asset_tag in content:
                print(f"SUCCESS: {asset_tag} found on page")
                result["success"] = True
            else:
                print(f"{asset_tag} not found on page")
                state2 = await osobja_frame2.evaluate("""() => {
                    const eqField = document.querySelector("input[name='equipmentno']");
                    return eqField ? eqField.value : 'NOT_FOUND';
                }""")
                print(f"Current equipmentno: {state2}")
        else:
            print("OSOBJA frame not found after save")

        await browser.close()


asyncio.run(main())
