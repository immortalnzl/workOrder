#!/usr/bin/env python3
"""
Capture ONLY the Elec.Safe.Results (xer) tab via point-and-click navigation.
Flow: Click Assets tab → wait for OSOBJA frame → click xer tab → dump HTML.
NO page.goto — only tab clicks within the OSOBJA frame.
"""
import asyncio
import json
import re
from pathlib import Path
from datetime import datetime, timezone

import sys
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")

from playwright.async_api import async_playwright

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"
SCREENS_DIR.mkdir(parents=True, exist_ok=True)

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


async def wait_for_mask_clear(page, timeout_ms=60000):
    waited = 0
    while waited < timeout_ms:
        try:
            masks = page.locator('div.x-mask:visible')
            if await masks.count() == 0:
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
    saved = []
    for f in page.frames:
        src = f.url
        if "about:blank" in src:
            continue
        m = re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src)
        sfn = m.group(1) if m else ("top_level" if src == page.url else "unknown")
        try:
            html = await f.content()
            safe = re.sub(r'[^A-Za-z0-9_-]', '_', label).lower()
            fname = f"alltabs2_tab_{safe}_{sfn}.html"
            (SCREENS_DIR / fname).write_text(html, encoding="utf-8")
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
    return saved


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. URL: {page.url}")
        await page.wait_for_timeout(3000)

        dump = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cdp_endpoint": CDP_ENDPOINT,
            "steps": [],
            "frames": [],
        }

        def log_step(msg):
            print(f"  [STEP] {msg}")
            dump["steps"].append(msg)

        log_step("Waiting for top bar tabs...")
        tabs = await wait_for_tabs(page)
        if tabs is None:
            log_step("FAILED: No tabs appeared")
            await browser.close()
            return
        log_step(f"Found {await tabs.count()} tabs")

        log_step("Clicking Assets tab...")
        assets_tab = page.get_by_role("tab", name="Assets")
        cnt = await assets_tab.count()
        if cnt == 0:
            log_step("FAILED: Assets tab not found")
            await browser.close()
            return
        await assets_tab.first.click(timeout=15000)
        await page.wait_for_timeout(10000)
        await wait_for_mask_clear(page)
        await dump_frames(page, "assets_screen", dump)

        log_step("Waiting for OSOBJA frame...")
        osobja_frame = await wait_for_osobja_frame(page)
        if osobja_frame is None:
            log_step("FAILED: OSOBJA frame never appeared")
            await browser.close()
            return
        log_step("OSOBJA frame found")

        log_step("Clicking Expand Left...")
        expand_left = osobja_frame.locator("a.uft-id-collapseleft").first
        elc = await expand_left.count()
        log_step(f"Expand Left count: {elc}")
        if elc == 0:
            log_step("FAILED: No Expand Left button")
            await browser.close()
            return
        await expand_left.first.click(timeout=15000)
        await page.wait_for_timeout(8000)
        await wait_for_mask_clear(page)
        await dump_frames(page, "asset_record_opened", dump)

        log_step("Clicking Elec.Safe.Results tab (uft-id-tab-xer)...")
        xer_tab = osobja_frame.locator("[role=tab][class*='uft-id-tab-xer']").first
        xc = await xer_tab.count()
        log_step(f"XER tab count: {xc}")
        if xc == 0:
            log_step("FAILED: XER tab not found")
            await browser.close()
            return
        try:
            await xer_tab.first.click(timeout=15000)
            await page.wait_for_timeout(8000)
            await wait_for_mask_clear(page)
        except Exception as e:
            log_step(f"FAILED to click XER: {e}")
            await browser.close()
            return

        await dump_frames(page, "tab_xer", dump)

        (OUT_DIR / "all_tabs_capture.json").write_text(
            json.dumps(dump, indent=2), encoding="utf-8"
        )
        log_step("=== XER CAPTURE COMPLETE ===")
        log_step(f"Total frames: {len(dump['frames'])}")

        await browser.close()


asyncio.run(main())
