#!/usr/bin/env python3
"""
Live deep-dive mapping of the WSJOBS (Work Orders) screen over CDP.

Flow:
  1. Connect to CDP at http://localhost:9222 (existing signed-in page on /web/base/COMMON)
  2. Click the "Work Orders" top tab (SFN WSJOBS)
  3. Wait for the WSJOBS iframe (SYSTEM_FUNCTION_NAME=WSJOBS in frame URL)
  4. For each tab in the WSJOBS screen (hdr default + 12 others):
       - Click the tab [role=tab][class*='uft-id-tab-<code>']
       - Wait for mask to clear + content to render
       - Dump frame HTML to screens/wso_<tab_label>.html
       - Extract named input/select/textarea fields + buttons
  5. Write workorder_mapping.json summary

Reuses patterns from agent1_simple.py / capture_ipm_grid.py.

Run:
  /home/kasm-user/Documents/workOrder/browser_automation/.venv/bin/python map_workorder_screen.py
"""

import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")

from playwright.async_api import async_playwright

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"
SCREENS_DIR.mkdir(parents=True, exist_ok=True)

CDP_ENDPOINT = "http://localhost:9222"

# WSJOBS tab codes (from existing tab_structure_map.json)
WSJOBS_TABS = [
    ("hdr", "Record View"),
    ("cmt", "Comments"),
    ("act", "Activities"),
    ("boo", "Book Labour"),
    ("vbh", "Book Vendor Hours"),
    ("par", "Parts"),
    ("ack", "Checklist"),
    ("tou", "Tools Usage"),
    ("aco", "Additional Costs"),
    ("clo", "Closing"),
    ("doc", "Documents"),
    ("cst", "Cost Summary"),
    ("xer", "Elec.Safe.Results"),
]


async def clean_text(t):
    return re.sub(r"\s+", " ", (t or "").strip())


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
            masks = page.locator("div.x-mask:visible")
            if await masks.count() == 0:
                return
        except Exception:
            return
        await page.wait_for_timeout(500)
        waited += 500
    print(f"    (mask still present after {timeout_ms}ms)")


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


async def find_wsjobs_frame(page, timeout_ms=120000):
    """Find the frame whose URL carries SYSTEM_FUNCTION_NAME=WSJOBS."""
    waited = 0
    while waited < timeout_ms:
        for f in page.frames:
            src = f.url or ""
            if "SYSTEM_FUNCTION_NAME=WSJOBS" in src:
                return f
        await page.wait_for_timeout(2000)
        waited += 2000
    return None


async def dump_frame_html(page, sfn, label, tag):
    """Dump every non-blank frame's HTML, keyed by sfn."""
    saved = []
    for f in page.frames:
        src = f.url or ""
        if "about:blank" in src:
            continue
        m = re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src)
        frame_sfn = m.group(1) if m else ("top_level" if src == page.url else "unknown")
        try:
            html = await f.content()
            safe = re.sub(r"[^A-Za-z0-9_-]", "_", label).lower()
            fname = f"wso_{tag}_{safe}_{frame_sfn}.html"
            (SCREENS_DIR / fname).write_text(html, encoding="utf-8")
            saved.append({
                "tag": tag,
                "label": label,
                "sfn": frame_sfn,
                "html_file": fname,
                "html_bytes": len(html),
                "url": src,
            })
            print(f"    Dumped {fname} ({len(html)} bytes)")
        except Exception as e:
            print(f"    Could not dump frame {src[:60]}: {e}")
    return saved


async def map_buttons_fields(frames, screen_label):
    """Extract named fields and buttons from all frames."""
    buttons = []
    fields = []
    for f in frames:
        src = f.url or ""
        if "about:blank" in src:
            continue
        sfn_m = re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src)
        sfn = sfn_m.group(1) if sfn_m else "unknown"

        btns = f.locator("button, a, [role=button], div.x-btn")
        bn = await btns.count()
        for i in range(bn):
            try:
                el = btns.nth(i)
                text = await get_text_safe(el)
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

    print(f"    Mapped {len(buttons)} buttons, {len(fields)} named fields for {screen_label}")
    return buttons, fields


async def main():
    dump = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cdp_endpoint": CDP_ENDPOINT,
        "screen": "Work Orders",
        "sfn": "WSJOBS",
        "steps": [],
        "frames_dumped": [],
        "tabs": [],
    }

    def log_step(msg):
        print(f"  [STEP] {msg}")
        dump["steps"].append(msg)

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. URL: {page.url}")
        await page.wait_for_timeout(3000)

        # === 1. Click Work Orders tab ===
        log_step("Clicking Work Orders top tab (SFN WSJOBS)...")
        tabs = await wait_for_tabs(page)
        if tabs is None:
            log_step("FAILED: No top bar tabs appeared")
            await browser.close()
            return
        log_step(f"Found {await tabs.count()} top tabs")

        wo_tab = page.get_by_role("tab", name="Work Orders")
        cnt = await wo_tab.count()
        if cnt == 0:
            log_step("FAILED: Work Orders tab not found")
            await browser.close()
            return
        await wo_tab.first.click(timeout=15000)
        await page.wait_for_timeout(10000)
        await wait_for_mask_clear(page)

        # === 2. Wait for WSJOBS frame ===
        log_step("Waiting for WSJOBS frame...")
        wsjobs_frame = await find_wsjobs_frame(page)
        if wsjobs_frame is None:
            log_step("FAILED: WSJOBS frame never appeared")
            await browser.close()
            return
        log_step(f"WSJOBS frame found")

        # Dump initial state (Record View / hdr tab)
        log_step("Dumping initial Record View (hdr tab)...")
        dump["frames_dumped"].extend(await dump_frame_html(page, "WSJOBS", "record_view", "initial"))
        btns, flds = await map_buttons_fields(page.frames, "wso_record_view_initial")
        dump["tabs"].append({
            "tab_code": "hdr",
            "tab_label": "Record View",
            "buttons": btns,
            "fields": flds,
            "html_files": [f["html_file"] for f in dump["frames_dumped"] if f["tag"] == "initial"],
        })

        # === 3. Activate each remaining tab ===
        for tab_code, tab_label in WSJOBS_TABS[1:]:
            log_step(f"Clicking tab '{tab_label}' (uft-id-tab-{tab_code})...")
            tab_sel = f"[role=tab][class*='uft-id-tab-{tab_code}']"
            tab = wsjobs_frame.locator(tab_sel).first
            tc = await tab.count()
            log_step(f"  Tab count: {tc}")
            if tc == 0:
                log_step(f"  SKIP: tab '{tab_label}' not found in WSJOBS frame")
                dump["tabs"].append({
                    "tab_code": tab_code,
                    "tab_label": tab_label,
                    "error": "tab not found",
                })
                continue
            await tab.first.click(timeout=15000)
            await page.wait_for_timeout(8000)
            await wait_for_mask_clear(page)

            # Give ExtJS a moment to render the tab panel
            await page.wait_for_timeout(3000)

            log_step(f"  Dumping '{tab_label}' content...")
            before = len(dump["frames_dumped"])
            dump["frames_dumped"].extend(await dump_frame_html(page, "WSJOBS", tab_label, tab_code))
            btns, flds = await map_buttons_fields(page.frames, f"wso_{tab_code}_{tab_label}")
            dump["tabs"][-1] if False else None
            # Append/update the tab entry
            dump["tabs"].append({
                "tab_code": tab_code,
                "tab_label": tab_label,
                "buttons": btns,
                "fields": flds,
                "html_files": [f["html_file"] for f in dump["frames_dumped"][before:]],
            })

        # === 4. Save ===
        out_path = OUT_DIR / "workorder_mapping.json"
        out_path.write_text(json.dumps(dump, indent=2), encoding="utf-8")
        log_step("=== WORKORDER MAPPING COMPLETE ===")
        log_step(f"Frames dumped: {len(dump['frames_dumped'])}")
        for t in dump["tabs"]:
            if "error" in t:
                log_step(f"  Tab {t['tab_label']} ({t['tab_code']}): {t['error']}")
            else:
                log_step(f"  Tab {t['tab_label']} ({t['tab_code']}): {len(t.get('buttons', []))} buttons, {len(t.get('fields', []))} fields")
        log_step(f"Written: {out_path}")

        await browser.close()


asyncio.run(main())
