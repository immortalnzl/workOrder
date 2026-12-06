#!/usr/bin/env python3
"""
Live point-and-click navigation dump for EAM mapping.
NO page.goto — only tab clicks and Expand Left/Right clicks.
Reuses the existing signed-in CDP session.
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


async def wait_for_mask_clear(page, timeout_ms=30000):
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


async def wait_for_tabs(page, timeout_ms=60000):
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


async def dump_frame_html(page, label, dump, sfn_hint=None):
    """Dump all frames on the current page."""
    saved = []
    for f in page.frames:
        src = f.url
        # Only dump EAM frames, not about:blank
        if "about:blank" in src:
            continue
        m = re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src)
        sfn = m.group(1) if m else (sfn_hint or "unknown")
        try:
            html = await f.content()
            safe = re.sub(r'[^A-Za-z0-9_-]', '_', label).lower()
            fname = f"live_{safe}_{sfn}.html"
            (SCREENS_DIR / fname).write_text(html, encoding="utf-8")
            dump["screens"].append({
                "label": label,
                "sfn": sfn,
                "html_file": fname,
                "html_bytes": len(html),
                "url": src,
            })
            dump["iframes"].append({
                "sfn": sfn,
                "src": src,
                "html_file": fname,
                "screen_label": label,
            })
            saved.append((label, sfn, fname, len(html)))
            print(f"    Dumped {fname} ({len(html)} bytes)")
        except Exception as e:
            print(f"    Could not dump frame {src[:60]}: {e}")
    return saved


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. Current URL: {page.url}")
        await page.wait_for_timeout(3000)

        dump = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cdp_endpoint": CDP_ENDPOINT,
            "top_bar": [],
            "screens": [],
            "iframes": [],
            "tabs_per_screen": {},
            "buttons_per_screen": {},
            "fields_per_screen": {},
        }

        # === 1. Wait for and map top bar tabs ===
        print("\n--- Waiting for top bar tabs ---")
        tabs = await wait_for_tabs(page)
        if tabs is None:
            print("  No tabs appeared — session may be broken")
            await browser.close()
            return

        n = await tabs.count()
        print(f"  Found {n} tabs")
        seen_labels = set()
        for i in range(n):
            el = tabs.nth(i)
            label = await get_text_safe(el)
            cls = await get_attr_safe(el, "class")
            tooltip = await get_attr_safe(el, "data-qtip")
            if not label or label in seen_labels:
                continue
            seen_labels.add(label)
            item = {"label": label, "class": cls, "tooltip": tooltip, "selector": "[role=tab]"}
            dump["top_bar"].append(item)
            print(f"  TAB: {label!r} (tooltip={tooltip})")

        # === 2. Dump top-level page ===
        top_html = await page.content()
        (SCREENS_DIR / "live_top_level.html").write_text(top_html, encoding="utf-8")
        print(f"\nTop-level HTML saved ({len(top_html)} bytes)")

        # === 3. Click each top bar tab via point-and-click ===
        # We re-fetch tabs each iteration since clicking changes the DOM
        for screen_label in ["Assets", "Work Orders"]:
            print(f"\n=== Clicking tab: {screen_label} ===")
            tab = page.get_by_role("tab", name=screen_label)
            cnt = await tab.count()
            if cnt == 0:
                print(f"  {screen_label} tab not found, skipping")
                continue
            visible = await tab.first.is_visible()
            if not visible:
                print(f"  {screen_label} tab not visible, skipping")
                continue

            await tab.first.click(timeout=15000)
            await page.wait_for_timeout(8000)
            await wait_for_mask_clear(page)

            cur_url = page.url
            print(f"  Now at: {cur_url[:120]}")

            # Dump all frames on this screen
            await dump_frame_html(page, screen_label, dump)

            # If Assets, open an asset record and map sub-tabs
            if screen_label == "Assets":
                await map_asset_record(page, dump)

            # Click START CENTRE to return to clean state before next tab
            print("  Returning to START CENTRE...")
            start_tab = page.get_by_role("tab", name="START CENTRE")
            sc_cnt = await start_tab.count()
            if sc_cnt > 0:
                await start_tab.first.click(timeout=15000)
                await page.wait_for_timeout(5000)
                await wait_for_mask_clear(page)

        # === 4. Save dump ===
        (OUT_DIR / "live_navigation_dump.json").write_text(
            json.dumps(dump, indent=2), encoding="utf-8"
        )
        print(f"\n=== LIVE DUMP COMPLETE ===")
        print(f"Top-bar items: {len(dump['top_bar'])}")
        print(f"Screens: {len(dump['screens'])}")
        print(f"IFrames: {len(dump['iframes'])}")

        await browser.close()


async def map_asset_record(page, dump):
    """Open an asset record, click each sub-tab, dump HTML."""
    print("\n--- Mapping asset record sub-tabs ---")

    # Wait for OSOBJA frame and grid
    await page.wait_for_timeout(3000)

    # Find the grid in the OSOBJA frame
    grid_frame = None
    for f in page.frames:
        if "SYSTEM_FUNCTION_NAME=OSOBJA" in f.url:
            grid_frame = f
            break

    if grid_frame is None:
        print("  Could not find OSOBJA frame")
        return

    # Wait for grid rows
    grid = grid_frame.locator("div[id^='readonlygrid-']").first
    gc = await grid.count()
    print(f"  Grid container count: {gc}")
    if gc == 0:
        print("  No grid found")
        return

    rows = grid.locator("tr.x-grid-row")
    nrows = await rows.count()
    print(f"  Grid rows: {nrows}")

    # Find first real asset (skip placeholders)
    target_idx = None
    placeholders = {"-NOT APPLICABLE", "-UNKNOWN", "Not an Asset", "Asset number Unknown"}
    for i in range(nrows):
        cells = rows.nth(i).locator("td.x-grid-cell")
        cc = await cells.count()
        if cc == 0:
            continue
        code = (await cells.nth(0).inner_text()).strip()
        print(f"    row {i}: {code!r}")
        if code and code not in placeholders:
            target_idx = i
            break

    if target_idx is None:
        print("  No real asset found")
        return

    print(f"  Opening asset at row {target_idx}...")
    await rows.nth(target_idx).locator("td.x-grid-cell").nth(0).click(timeout=20000)
    await page.wait_for_timeout(7000)
    await wait_for_mask_clear(page)

    # Expand Left to open record panel
    expand_left = grid_frame.locator("a.uft-id-collapseleft").first
    elc = await expand_left.count()
    print(f"  Expand Left count: {elc}")
    if elc > 0:
        await expand_left.first.click(timeout=15000)
        await page.wait_for_timeout(8000)
        await wait_for_mask_clear(page)

    # Now dump all frames (record panel may have its own frame)
    await dump_frame_html(page, "asset_record", dump)

    # Find sub-tabs in the record
    # Re-fetch frames since DOM changed
    sub_tabs = page.locator("[role=tab][class*='uft-id-tab-']")
    st_count = await sub_tabs.count()
    print(f"  Sub-tabs found: {st_count}")

    tab_infos = []
    for i in range(st_count):
        el = sub_tabs.nth(i)
        label = await get_text_safe(el)
        cls = await get_attr_safe(el, "class")
        if not label:
            continue
        # Extract tab code from class (uft-id-tab-<code>)
        m = re.search(r"uft-id-tab-([a-zA-Z0-9]+)", cls or "")
        tab_code = m.group(1) if m else "unknown"
        tab_infos.append((label, tab_code, cls))
        print(f"    Sub-tab: {label!r} (code={tab_code})")

    # Click each sub-tab and dump its HTML
    for label, tab_code, cls in tab_infos:
        print(f"\n    Clicking sub-tab: {label!r} (code={tab_code})")
        try:
            tab_el = page.locator(f"[role=tab][class*='uft-id-tab-{tab_code}']").first
            await tab_el.click(timeout=15000)
            await page.wait_for_timeout(5000)
            await wait_for_mask_clear(page)

            # Dump all frames after clicking this tab
            await dump_frame_html(page, f"asset_record_{label}", dump, sfn_hint=tab_code)

            # Map buttons and fields in current frames
            await map_buttons_fields(page, dump, f"asset_record_{label}")

        except Exception as e:
            print(f"    Could not click {label}: {e}")


async def map_buttons_fields(page, dump, screen_label):
    """Map buttons and enterable fields in all frames on current page."""
    buttons = []
    fields = []

    for f in page.frames:
        src = f.url
        if "about:blank" in src:
            continue

        # Buttons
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
                        "frame_sfn": re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src).group(1) if re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src) else "unknown",
                        "text": text,
                        "tooltip": qtip,
                        "uft_ids": uft_ids,
                        "tag": await el.evaluate("el => el.tagName"),
                    })
            except Exception:
                pass

        # Fields
        flds = f.locator("input, select, textarea, [contenteditable='true']")
        fn = await flds.count()
        for i in range(fn):
            try:
                el = flds.nth(i)
                fields.append({
                    "frame_sfn": re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src).group(1) if re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src) else "unknown",
                    "name": await get_attr_safe(el, "name"),
                    "type": await get_attr_safe(el, "type") or "text",
                    "label": await get_attr_safe(el, "aria-label") or "",
                    "placeholder": await get_attr_safe(el, "placeholder"),
                    "readonly": await get_attr_safe(el, "readonly") is not None,
                    "disabled": await get_attr_safe(el, "disabled") is not None,
                    "tag": await el.evaluate("el => el.tagName"),
                })
            except Exception:
                pass

    dump["buttons_per_screen"][screen_label] = buttons
    dump["fields_per_screen"][screen_label] = fields
    print(f"    Mapped {len(buttons)} buttons, {len(fields)} fields for {screen_label}")


asyncio.run(main())
