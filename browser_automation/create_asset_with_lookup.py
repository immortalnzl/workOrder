#!/usr/bin/env python3
"""
Create a test asset in EAM with proper lookup field handling.
Flow: Assets tab -> Add -> Fill equipmentno -> Description Code lookup -> Save
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"


async def main():
    asset_tag = sys.argv[1] if len(sys.argv) > 1 else "TEST-AUTO-003"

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
        osobja_frame = None
        for f in page.frames:
            if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                osobja_frame = f
                break
        if not osobja_frame:
            print("OSOBJA frame not found")
            await browser.close()
            return
        print("OSOBJA frame found")

        # Click Add
        print("Clicking Add/New Record...")
        await osobja_frame.evaluate("""() => {
            const btn = document.querySelector('a.uft-id-newrec');
            if (btn) { btn.click(); return true; }
            return false;
        }""")
        await page.wait_for_timeout(8000)

        # Fill equipmentno
        print("Filling equipmentno...")
        fill_result = await osobja_frame.evaluate(f"""(assetTag) => {{
            const eqField = document.querySelector("input[name='equipmentno']");
            if (eqField && !eqField.readOnly) {{
                eqField.value = assetTag;
                eqField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                return {{ success: true }};
            }}
            return {{ success: false }};
        }}""", asset_tag)
        print(f"equipmentno: {fill_result}")

        # Fill organization
        await osobja_frame.evaluate("""() => {
            const orgField = document.querySelector("input[name='organization']");
            if (orgField && !orgField.readOnly) {
                orgField.value = 'CM';
                orgField.dispatchEvent(new Event('input', { bubbles: true }));
            }
        }""")
        print("organization: CM")

        # Click Description Code magnifying glass
        print("Clicking Description Code magnifying glass...")
        # The class field has a magnifying glass trigger next to it
        await osobja_frame.evaluate("""() => {
            // Find the class field and its trigger
            const classInput = document.querySelector("input[name='class']");
            if (classInput) {
                // Look for a trigger button nearby (magnifying glass)
                const parent = classInput.closest('.x-form-item') || classInput.parentElement;
                const trigger = parent.querySelector('.x-form-trigger') || parent.querySelector('img[src*="magnifying"]') || parent.querySelector('.x-form-trigger-wrap');
                if (trigger) {
                    trigger.click();
                    return true;
                }
            }
            return false;
        }""")
        await page.wait_for_timeout(3000)
        print("Clicked Description Code trigger")

        # Now look for the lookup popup and enter description
        # The lookup typically opens a new window/frame
        await page.wait_for_timeout(2000)

        # Check all frames for lookup popup
        for i, f in enumerate(page.frames):
            content = await f.content()
            if "Description" in content or "description" in content.lower():
                print(f"Frame {i} might be lookup: {f.url[:80]}...")
                # Try to enter description in the lookup search field
                try:
                    await f.evaluate("""() => {
                        const descField = document.querySelector("input[name='description']") || document.querySelector("input[name='descriptioncode']") || document.querySelector("input[name='search']");
                        if (descField) {
                            descField.value = 'Test';
                            descField.dispatchEvent(new Event('input', { bubbles: true }));
                            return true;
                        }
                        return false;
                    }""")
                    print("Entered description in lookup")
                except:
                    pass

        # Click Save
        print("Clicking Save...")
        await osobja_frame.evaluate("""() => {
            const btn = document.querySelector('a.uft-id-saverec');
            if (btn) { btn.click(); return true; }
            return false;
        }""")
        await page.wait_for_timeout(8000)

        # Verify
        content = await osobja_frame.content()
        if asset_tag in content:
            print(f"SUCCESS: {asset_tag} found on page")
        else:
            print(f"{asset_tag} not found on page")

        await browser.close()


asyncio.run(main())
