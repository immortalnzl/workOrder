#!/usr/bin/env python3
"""
Create a test asset in EAM via direct DOM manipulation (frame.evaluate).
Bypasses ExtJS mask issues by running JavaScript directly in the iframe context.

Usage:
    .venv/bin/python create_test_asset_v2.py <asset_tag> [description] [organization]
"""
import asyncio
import json
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.async_api import async_playwright

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
OUT_DIR.mkdir(parents=True, exist_ok=True)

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
    asset_tag = sys.argv[1] if len(sys.argv) > 1 else "TEST-AUTO-001"
    description = sys.argv[2] if len(sys.argv) > 2 else "Test Asset - Auto Created"
    organization = sys.argv[3] if len(sys.argv) > 3 else "CM"

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. URL: {page.url}")
        await page.wait_for_timeout(3000)

        result = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "asset_tag": asset_tag,
            "description": description,
            "organization": organization,
            "steps": [],
            "success": False,
            "error": None,
        }

        def log_step(msg):
            print(f"  [STEP] {msg}")
            result["steps"].append(msg)

        # === 1. Click Assets tab with force ===
        log_step("Clicking Assets tab...")
        await page.wait_for_timeout(3000)
        assets_tab = page.get_by_role("tab", name="Assets")
        cnt = await assets_tab.count()
        if cnt == 0:
            log_step("FAILED: Assets tab not found")
            result["error"] = "Assets tab not found"
            await browser.close()
            return
        await assets_tab.first.click(timeout=15000, force=True)
        await page.wait_for_timeout(10000)
        log_step("Assets tab clicked")

        # === 2. Wait for OSOBJA frame ===
        log_step("Waiting for OSOBJA frame...")
        osobja_frame = None
        waited = 0
        while waited < 120000:
            for f in page.frames:
                if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                    osobja_frame = f
                    break
            if osobja_frame:
                break
            await page.wait_for_timeout(2000)
            waited += 2000
        if not osobja_frame:
            log_step("FAILED: OSOBJA frame never appeared")
            result["error"] = "OSOBJA frame never appeared"
            await browser.close()
            return
        log_step(f"OSOBJA frame found: {osobja_frame.url[:80]}...")

        # === 3. Click Add button via frame.evaluate ===
        log_step("Clicking Add/New Record via JavaScript...")
        try:
            await osobja_frame.evaluate("""() => {
                const btn = document.querySelector('a.uft-id-newrec');
                if (btn) { btn.click(); return true; }
                return false;
            }""")
            log_step("Add button clicked via JS")
        except Exception as e:
            log_step(f"Could not click Add via JS: {e}")
            result["error"] = f"Add button click failed: {e}"
            await browser.close()
            return

        await page.wait_for_timeout(8000)
        log_step("Waited for new record form")

        # === 4. Fill fields via frame.evaluate ===
        log_step("Filling fields via JavaScript...")
        fill_js = f"""() => {{
            const assetTag = {json.dumps(asset_tag)};
            const desc = {json.dumps(description)};
            const org = {json.dumps(organization)};
            const results = {{}};

            const eqField = document.querySelector("input[name='equipmentno']");
            if (eqField && !eqField.readOnly) {{
                eqField.value = assetTag;
                eqField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                results.equipmentno = assetTag;
            }} else {{
                results.equipmentno = 'NOT_FOUND_OR_READONLY';
            }}

            const orgField = document.querySelector("input[name='organization']");
            if (orgField && !orgField.readOnly) {{
                orgField.value = org;
                orgField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                results.organization = org;
            }} else {{
                results.organization = 'NOT_FOUND_OR_READONLY';
            }}

            const classField = document.querySelector("input[name='class']");
            if (classField && !classField.readOnly) {{
                classField.value = 'Clinical Equipment';
                classField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                results.class = 'Clinical Equipment';
            }} else {{
                results.class = 'NOT_FOUND_OR_READONLY';
            }}

            const snField = document.querySelector("input[name='serialnumber']");
            if (snField && !snField.readOnly) {{
                snField.value = 'SN-' + assetTag;
                snField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                results.serialnumber = 'SN-' + assetTag;
            }} else {{
                results.serialnumber = 'NOT_FOUND_OR_READONLY';
            }}

            const modelField = document.querySelector("input[name='model']");
            if (modelField && !modelField.readOnly) {{
                modelField.value = 'Test Model';
                modelField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                results.model = 'Test Model';
            }} else {{
                results.model = 'NOT_FOUND_OR_READONLY';
            }}

            const mfgField = document.querySelector("input[name='manufacturer']");
            if (mfgField && !mfgField.readOnly) {{
                mfgField.value = 'Test Manufacturer';
                mfgField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                results.manufacturer = 'Test Manufacturer';
            }} else {{
                results.manufacturer = 'NOT_FOUND_OR_READONLY';
            }}

            const deptField = document.querySelector("input[name='department']");
            if (deptField && !deptField.readOnly) {{
                deptField.value = org;
                deptField.dispatchEvent(new Event('input', {{ bubbles: true }}));
                results.department = org;
            }} else {{
                results.department = 'NOT_FOUND_OR_READONLY';
            }}

            return results;
        }}"""
        try:
            fill_result = await osobja_frame.evaluate(fill_js)
            log_step(f"Field fill result: {json.dumps(fill_result)}")
            result["fields_filled"] = fill_result
        except Exception as e:
            log_step(f"Could not fill fields via JS: {e}")
            result["fields_failed"] = str(e)

        # === 5. Click Save via frame.evaluate ===
        log_step("Clicking Save via JavaScript...")
        try:
            save_result = await osobja_frame.evaluate("""() => {
                const btn = document.querySelector('a.uft-id-saverec');
                if (btn) {
                    btn.click();
                    return { clicked: true, qtip: btn.getAttribute('data-qtip') };
                }
                return { clicked: false, reason: 'Save button not found' };
            }""")
            log_step(f"Save result: {json.dumps(save_result)}")
        except Exception as e:
            log_step(f"Could not click Save via JS: {e}")

        await page.wait_for_timeout(8000)

        # === 6. Verify ===
        log_step("Verifying asset creation...")
        await page.wait_for_timeout(3000)
        page_content = await page.content()
        if asset_tag in page_content:
            log_step(f"SUCCESS: Asset tag '{asset_tag}' found on page")
            result["success"] = True
        else:
            log_step(f"WARNING: Asset tag '{asset_tag}' not found on page")
            result["success"] = None

        # Save result
        result_file = OUT_DIR / f"create_asset_{asset_tag}_result_v2.json"
        result_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"\nResult saved to: {result_file}")
        print(f"Success: {result['success']}")

        await browser.close()


asyncio.run(main())
