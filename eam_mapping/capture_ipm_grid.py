#!/usr/bin/env python3
"""
Capture IPM Schedules grid internals via point-and-click navigation.
Flow: Click Assets tab → click IPM Schedules tab (ppm) → dump frame HTML.
NO page.goto — only tab clicks.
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
            fname = f"ipm_{safe}_{sfn}.html"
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


async def map_buttons_fields(page, dump, screen_label):
    buttons = []
    fields = []

    for f in page.frames:
        src = f.url
        if "about:blank" in src:
            continue
        sfn_m = re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src)
        sfn = sfn_m.group(1) if sfn_m else "unknown"

        btns = f.locator("button, a, [role=button], div.x-btn")
        bn = await btns.count()
        for i in range(bn):
            try:
                el = btns.nth(i)
                text = (await get_text_safe(el)) or ""
                qtip = await get_attr_safe(el, "data-qtip")
                cls = await get_attr_safe(el, "class") or ""
                uft_ids = re.findall(r"uft-id-\w+", cls)
                if text or qtip or uft_ids:
                    buttons.append({
                        "frame_sfn": sfn,
                        "text": text,
                        "tooltip": qtip,
                        "uft_ids": uft_ids,
                        "tag": await el.evaluate("el => el.tagName"),
                    })
            except Exception:
                pass

        flds = f.locator("input, select, textarea, [contenteditable='true']")
        fn = await flds.count()
        for i in range(fn):
            try:
                el = flds.nth(i)
                name = await get_attr_safe(el, "name")
                if not name:
                    continue
                fields.append({
                    "frame_sfn": sfn,
                    "name": name,
                    "type": await get_attr_safe(el, "type") or "text",
                    "label": await get_attr_safe(el, "aria-label") or "",
                    "placeholder": await get_attr_safe(el, "placeholder"),
                    "readonly": await get_attr_safe(el, "readonly") is not None,
                    "disabled": await get_attr_safe(el, "disabled") is not None,
                    "tag": await el.evaluate("el => el.tagName"),
                })
            except Exception:
                pass

    dump.setdefault("buttons_per_screen", {})[screen_label] = buttons
    dump.setdefault("fields_per_screen", {})[screen_label] = fields
    print(f"    Mapped {len(buttons)} buttons, {len(fields)} named fields for {screen_label}")
    return buttons, fields


async def find_ipm_fields(fields):
    ipm_fields = []
    for f in fields:
        name = f.get("name", "").lower()
        if any(k in name for k in ["ipm", "pm", "duedate", "due_date", "schedule", "perform", "period"]):
            ipm_fields.append(f)
    return ipm_fields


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
            "buttons_per_screen": {},
            "fields_per_screen": {},
        }

        def log_step(msg):
            print(f"  [STEP] {msg}")
            dump["steps"].append(msg)

        # === 1. Wait for tabs ===
        log_step("Waiting for top bar tabs...")
        tabs = await wait_for_tabs(page)
        if tabs is None:
            log_step("FAILED: No tabs appeared")
            await browser.close()
            return
        log_step(f"Found {await tabs.count()} tabs")

        # === 2. Click Assets tab ===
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
        await map_buttons_fields(page, dump, "assets_screen")

        # === 3. Wait for OSOBJA frame ===
        log_step("Waiting for OSOBJA frame...")
        grid_frame = await wait_for_osobja_frame(page)
        if grid_frame is None:
            log_step("FAILED: OSOBJA frame never appeared")
            await browser.close()
            return
        log_step(f"OSOBJA frame found")

        # === 4. Click IPM Schedules tab ===
        log_step("Clicking IPM Schedules tab (uft-id-tab-ppm)...")
        ipm_tab = grid_frame.locator("[role=tab][class*='uft-id-tab-ppm']").first
        itc = await ipm_tab.count()
        log_step(f"IPM Schedules tab count: {itc}")
        if itc == 0:
            log_step("FAILED: IPM Schedules tab not found in OSOBJA frame")
            await browser.close()
            return
        await ipm_tab.first.click(timeout=15000)
        await page.wait_for_timeout(8000)
        await wait_for_mask_clear(page)

        # === 5. Dump frames after IPM tab click ===
        await dump_frames(page, "ipm_schedules_tab", dump)
        await map_buttons_fields(page, dump, "ipm_schedules_tab")

        # === 6. Save ===
        (OUT_DIR / "ipm_grid_capture.json").write_text(
            json.dumps(dump, indent=2), encoding="utf-8"
        )
        log_step("=== CAPTURE COMPLETE ===")
        log_step(f"Frames dumped: {len(dump['frames'])}")
        for screen, btns in dump.get("buttons_per_screen", {}).items():
            log_step(f"  {screen}: {len(btns)} buttons")
        for screen, flds in dump.get("fields_per_screen", {}).items():
            ipm_fields = await find_ipm_fields(flds)
            log_step(f"  {screen}: {len(flds)} fields, {len(ipm_fields)} IPM-related")
            for f in ipm_fields[:15]:
                log_step(f"    IPM field: {f['name']} (type={f['type']}, readonly={f['readonly']})")

        await browser.close()


asyncio.run(main())
