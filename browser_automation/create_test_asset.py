#!/usr/bin/env python3
"""
Create a test asset in EAM via point-and-click CDP automation.
Follows the SOP 'Create an Asset v4.docx' workflow.

Usage:
    .venv/bin/python create_test_asset.py <asset_tag> [description] [organization]

Example:
    .venv/bin/python create_test_asset.py TEST-AUTO-001 "Test Asset" CM
"""
import asyncio
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.async_api import async_playwright
from eam_locators import (
    ASSET_LOCATORS, ASSET_RECORD_LOCATORS, EAM_ENVIRONMENTS,
    get_environment_config,
)

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
OUT_DIR.mkdir(parents=True, exist_ok=True)

CDP_ENDPOINT = "http://localhost:9222"


async def get_text_safe(locator):
    try:
        return (await locator.inner_text(timeout=3000)).strip()
    except Exception:
        return ""


async def get_attr_safe(locator, attr):
    try:
        return await locator.get_attribute(attr, timeout=3000)
    except Exception:
        return None


async def wait_for_mask_clear(page, timeout_ms=120000):
    """Wait until the ExtJS loading mask is no longer covering the page.

    The mask div may always exist in the DOM but with visibility: hidden when inactive.
    We check the computed style to determine if it's actually blocking.
    """
    waited = 0
    while waited < timeout_ms:
        try:
            # Check if any x-mask element has visibility: visible (blocking)
            masks = page.locator('div.x-mask')
            n = await masks.count()
            blocking = False
            for i in range(n):
                m = masks.nth(i)
                # Check if the mask is actually visible/blocking
                is_visible = await m.is_visible()
                if is_visible:
                    # Also check computed visibility
                    style = await m.get_attribute("style")
                    if style and "visibility: hidden" in style:
                        continue  # Hidden mask, not blocking
                    blocking = True
                    break
            if not blocking:
                return
        except Exception:
            return
        await page.wait_for_timeout(500)
        waited += 500
    print(f"  (mask still present after {timeout_ms}ms)")


async def wait_for_tabs(page, timeout_ms=120000):
    waited = 0
    while waited < timeout_ms:
        try:
            tabs = page.locator("[role=tab]")
            n = await tabs.count()
            if n > 0:
                for i in range(n):
                    if await tabs.nth(i).is_visible():
                        return tabs
        except Exception:
            pass
        await page.wait_for_timeout(2000)
        waited += 2000
    return None


async def wait_for_osobja_frame(page, timeout_ms=120000):
    waited = 0
    while waited < timeout_ms:
        for f in page.frames:
            if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
                return f
        await page.wait_for_timeout(2000)
        waited += 2000
    return None


async def dump_frames(page, label, dump):
    for f in page.frames:
        src = f.url
        if "about:blank" in src:
            continue
        m = re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src)
        sfn = m.group(1) if m else ("top_level" if src == page.url else "unknown")
        try:
            html = await f.content()
            safe = re.sub(r'[^A-Za-z0-9_-]', '_', label).lower()
            fname = f"create_asset_{safe}_{sfn}.html"
            (OUT_DIR / "screens" / fname).write_text(html, encoding="utf-8")
            dump["frames"].append({
                "label": label,
                "sfn": sfn,
                "html_file": fname,
                "html_bytes": len(html),
                "url": src,
            })
            print(f"    Dumped {fname} ({len(html)} bytes)")
        except Exception as e:
            print(f"    Could not dump frame {src[:60]}: {e}")


async def fill_field_force(page, frame, name, value, label=""):
    """Fill a field using force click to bypass mask interception."""
    field = frame.locator(f"input[name='{name}']").first
    cnt = await field.count()
    if cnt == 0:
        print(f"  Field '{name}' not found")
        return False
    try:
        # Force click to focus (bypasses actionability checks)
        await field.first.click(timeout=10000, force=True)
        await page.wait_for_timeout(500)
        # Use keyboard to type (after focus)
        await page.keyboard.type(value, delay=10)
        print(f"  Set {name} = {value} ({label})")
        return True
    except Exception as e:
        print(f"  Could not fill {name}: {e}")
        return False


async def click_force(page, locator, label="", timeout=15000):
    """Click with force=True to bypass mask interception."""
    try:
        await locator.first.click(timeout=timeout, force=True)
        print(f"  Clicked {label}")
        return True
    except Exception as e:
        print(f"  Could not click {label}: {e}")
        return False


async def main():
    asset_tag = sys.argv[1] if len(sys.argv) > 1 else "TEST-AUTO-001"
    description = sys.argv[2] if len(sys.argv) > 2 else "Test Asset - Auto Created"
    organization = sys.argv[3] if len(sys.argv) > 3 else "CM"

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. URL: {page.url}")
        print(f"Creating asset: {asset_tag} - {description} (org: {organization})")
        await page.wait_for_timeout(3000)

        result = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cdp_endpoint": CDP_ENDPOINT,
            "asset_tag": asset_tag,
            "description": description,
            "organization": organization,
            "steps": [],
            "frames": [],
            "fields_filled": [],
            "fields_failed": [],
            "success": False,
            "error": None,
        }

        def log_step(msg):
            print(f"  [STEP] {msg}")
            result["steps"].append(msg)

        # === 1. Wait for tabs ===
        log_step("Waiting for top bar tabs...")
        tabs = await wait_for_tabs(page)
        if tabs is None:
            log_step("FAILED: No tabs appeared")
            result["error"] = "No tabs appeared"
            await browser.close()
            return
        log_step(f"Found {await tabs.count()} tabs")

        # === 2. Click Assets tab ===
        log_step("Clicking Assets tab...")
        assets_tab = page.get_by_role("tab", name="Assets")
        cnt = await assets_tab.count()
        if cnt == 0:
            log_step("FAILED: Assets tab not found")
            result["error"] = "Assets tab not found"
            await browser.close()
            return
        await click_force(page, assets_tab, "Assets tab")
        await page.wait_for_timeout(10000)
        await wait_for_mask_clear(page)
        await dump_frames(page, "assets_screen", result)

        # === 3. Wait for OSOBJA frame ===
        log_step("Waiting for OSOBJA frame...")
        osobja_frame = await wait_for_osobja_frame(page)
        if osobja_frame is None:
            log_step("FAILED: OSOBJA frame never appeared")
            result["error"] = "OSOBJA frame never appeared"
            await browser.close()
            return
        log_step(f"OSOBJA frame found")

        # === 4. Click Add (New Record) ===
        log_step("Clicking Add / New Record (uft-id-newrec)...")
        add_btn = osobja_frame.locator("a.uft-id-newrec").first
        add_cnt = await add_btn.count()
        log_step(f"Add button count: {add_cnt}")
        if add_cnt == 0:
            log_step("FAILED: Add button not found")
            result["error"] = "Add button not found"
            await browser.close()
            return
        await click_force(page, add_btn, "Add/New Record button")
        await page.wait_for_timeout(8000)
        await wait_for_mask_clear(page)
        await dump_frames(page, "asset_record_new", result)

        # === 5. Fill in required fields ===
        log_step("Filling in asset fields...")

        # Equipment Number (Asset Tag) - REQUIRED
        ok = await fill_field_force(page, osobja_frame, "equipmentno", asset_tag, "Asset Tag")
        if ok:
            result["fields_filled"].append("equipmentno")
        else:
            result["fields_failed"].append("equipmentno")

        # Organization (might be auto-populated to CM)
        ok = await fill_field_force(page, osobja_frame, "organization", organization, "Organization")
        if ok:
            result["fields_filled"].append("organization")
        else:
            result["fields_failed"].append("organization")

        # Serial Number
        ok = await fill_field_force(page, osobja_frame, "serialnumber", f"SN-{asset_tag}", "Serial Number")
        if ok:
            result["fields_filled"].append("serialnumber")
        else:
            result["fields_failed"].append("serialnumber")

        # Model
        ok = await fill_field_force(page, osobja_frame, "model", "Test Model", "Model")
        if ok:
            result["fields_filled"].append("model")
        else:
            result["fields_failed"].append("model")

        # Manufacturer
        ok = await fill_field_force(page, osobja_frame, "manufacturer", "Test Manufacturer", "Manufacturer")
        if ok:
            result["fields_filled"].append("manufacturer")
        else:
            result["fields_failed"].append("manufacturer")

        # Department (Service Contact)
        ok = await fill_field_force(page, osobja_frame, "department", "CM", "Department/Service Contact")
        if ok:
            result["fields_filled"].append("department")
        else:
            result["fields_failed"].append("department")

        # equipmentdesc is readonly (auto-populated from Description Code lookup)
        log_step("  Skipping equipmentdesc (readonly - auto-populated from Description Code)")

        # === 6. Click Save ===
        log_step("Clicking Save (uft-id-saverec)...")
        save_btn = osobja_frame.locator("a.uft-id-saverec").first
        save_cnt = await save_btn.count()
        log_step(f"Save button count: {save_cnt}")
        if save_cnt == 0:
            log_step("FAILED: Save button not found")
            result["error"] = "Save button not found"
            await browser.close()
            return
        await click_force(page, save_btn, "Save Record button")
        await page.wait_for_timeout(8000)
        await wait_for_mask_clear(page)
        await dump_frames(page, "asset_saved", result)

        # === 7. Verify ===
        log_step("Verifying asset was created...")
        await page.wait_for_timeout(3000)

        page_content = await page.content()
        if asset_tag in page_content:
            log_step(f"SUCCESS: Asset tag '{asset_tag}' found on page after save")
            result["success"] = True
        else:
            log_step(f"WARNING: Asset tag '{asset_tag}' not found on page - may still have been created")
            result["success"] = None

        # === 8. Save result ===
        result_file = OUT_DIR / f"create_asset_{asset_tag}_result.json"
        result_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"\nResult saved to: {result_file}")
        print(f"Fields filled: {result['fields_filled']}")
        print(f"Fields failed: {result['fields_failed']}")
        print(f"Success: {result['success']}")

        await browser.close()


asyncio.run(main())
