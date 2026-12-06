#!/usr/bin/env python3
"""
Phase 2: Navigate to each distinct screen (SFN) over CDP, capture frame/iframe
info, dump per-iframe HTML to screens/<sfn>_frame.html, and write navigation_dump.json.
Read-only: clicks tabs/menu items only; never edits EAM data.

Scope assumption: screens are deduped by SYSTEM_FUNCTION_NAME (one representative
navigated per SFN). The full 244-leaf menu inventory is preserved in leaf_screens.
"""
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/eam_mapping/.venv/lib/python3.12/site-packages")
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/eam_mapping")

from map_menus import (open_main_menu, close_all_menus, clean_text, visible_menu_ids,
                       MAX_DEPTH)
from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"
OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"
SCREENS_DIR.mkdir(parents=True, exist_ok=True)
DUMP_PATH = OUT_DIR / "navigation_dump.json"


def sfn_from_url(url):
    m = re.search(r'[?&]SYSTEM_FUNCTION_NAME=([A-Za-z0-9_]+)', url or "")
    if m:
        return m.group(1).upper()
    m = re.search(r'/web/base/([A-Za-z0-9_]{4,})', url or "")
    if m:
        return m.group(1).upper()
    return None


async def kind_from_html(html):
    h = html or ""
    if "runtabreport" in h or "cognos" in h.lower():
        return "report"
    if "readonlygrid-" in h or "x-grid" in h:
        return "list"
    if "treepanel-" in h:
        return "tree"
    return "form"


async def find_item(container, label):
    its = container.locator("div.x-menu-item")
    for i in range(await its.count()):
        it = its.nth(i)
        text_el = it.locator("span.x-menu-item-text").first
        if await text_el.count():
            lab = await clean_text(await text_el.inner_text())
        else:
            lab = await clean_text(await it.inner_text())
        if lab == label:
            return it.locator("a.x-menu-item-link").first
    return None


async def navigate_to_path(page, path):
    await close_all_menus(page)
    if not path:
        return
    container = await open_main_menu(page, path[0])
    if container is None:
        raise RuntimeError(f"could not open menu {path[0]!r}")
    if len(path) == 1:
        item = await find_item(container, path[0])
        if item and await item.count():
            await item.click(timeout=8000)
        return
    for idx in range(1, len(path)):
        seg = path[idx]
        is_last = (idx == len(path) - 1)
        item = await find_item(container, seg)
        if item is None or await item.count() == 0:
            raise RuntimeError(f"menu item not found: {seg!r} (path {path})")
        if is_last:
            await item.click(timeout=8000)
            return
        # folder: hover to reveal submenu
        my_id = await container.get_attribute("id")
        exclude = {my_id} if my_id else set()
        before = await visible_menu_ids(page, exclude)
        try:
            await item.hover(timeout=4000)
        except Exception:
            await container.hover(timeout=4000)
        await asyncio.sleep(0.9)
        after = await visible_menu_ids(page, exclude)
        new_ids = after - before
        if new_ids:
            sub_id = sorted(new_ids)[0]
            container = page.locator(f"div.x-menu[id='{sub_id}']")
        # else keep current container (submenu may replace in place)


async def settle(page):
    await page.wait_for_load_state("domcontentloaded", timeout=30000)
    # wait for ExtJS load mask to clear (non-fatal timeout)
    try:
        await page.locator("div.x-mask:visible").wait_for(state="hidden", timeout=20000)
    except Exception:
        pass
    await asyncio.sleep(0.5)


async def capture_screen(page, entry):
    """Navigate to entry's path, then capture URL/title/frames + dump HTML."""
    path = entry["nav_path"].split(" > ")
    try:
        await navigate_to_path(page, path)
    except Exception as e:
        return {"error": f"navigation failed: {e}", "nav_path": entry["nav_path"]}
    await settle(page)
    result = {
        "name": entry["label"],
        "nav_path": entry["nav_path"],
        "sfn": entry["sfn"],
        "url": page.url,
        "title": await page.title(),
        "error": None,
        "frames": [],
    }
    sfn = entry["sfn"]
    # child frames (iframes)
    child_frames = [f for f in page.frames if f.url != page.url]
    any_child = len(child_frames) > 0
    for ci, f in enumerate(child_frames):
        try:
            fe = await f.frame_element()
        except Exception:
            fe = None
        fid = await fe.get_attribute("id") if fe else None
        fname = await fe.get_attribute("name") if fe else None
        fsrc = f.url
        fsfn = sfn_from_url(fsrc)
        pframe = f.parent_frame
        parent_sfn = None
        if pframe and pframe.url != page.url:
            parent_sfn = sfn_from_url(pframe.url)
        try:
            html = await f.content()
        except Exception as e:
            html = ""
            result.setdefault("frame_errors", []).append(f"frame {fsrc} dump failed: {e}")
        # Use the SCREEN's SFN (not the iframe src's SYSTEM_FUNCTION_NAME) for the filename,
        # because EAM reuses one loadmain iframe whose src SYSTEM_FUNCTION_NAME is stuck at SSRECV
        # and does not reflect the actual screen being shown.
        base = sfn or "frame"
        suffix = f"_{ci}" if len(child_frames) > 1 else ""
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", base)
        html_file = f"screens/{safe}{suffix}_frame.html"
        try:
            (SCREENS_DIR / f"{safe}{suffix}_frame.html").write_text(html or "", encoding="utf-8")
        except Exception as e:
            html_file = None
            result.setdefault("frame_errors", []).append(f"write {html_file} failed: {e}")
        k = await kind_from_html(html)
        result["frames"].append({
            "sfn": fsfn,
            "src": fsrc,
            "id": fid,
            "name": fname,
            "html_file": html_file,
            "kind": k,
            "parent_sfn": parent_sfn,
        })
        print(f"    iframe srcsfn={fsfn} kind={k} -> {html_file}")
    if not any_child:
        # screen rendered into main shell (no child iframe): dump main page html
        try:
            html = await page.content()
        except Exception:
            html = ""
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", sfn or "shell")
        html_file = f"screens/{safe}_frame.html"
        try:
            (SCREENS_DIR / f"{safe}_frame.html").write_text(html or "", encoding="utf-8")
        except Exception as e:
            html_file = None
            result["frame_errors"] = result.get("frame_errors", []) + [f"shell write failed: {e}"]
        result["frames"].append({
            "sfn": sfn, "src": page.url, "id": None, "name": None,
            "html_file": html_file, "kind": await kind_from_html(html), "parent_sfn": None,
        })
        print(f"    shell screen sfn={sfn} -> {html_file}")
    return result


async def main():
    dump = json.loads(DUMP_PATH.read_text())
    leaf_screens = dump.get("leaf_screens", [])
    # distinct SFNs, first occurrence, preserving order
    seen = set()
    distinct = []
    for l in leaf_screens:
        sfn = l.get("sfn")
        if sfn and sfn not in seen:
            seen.add(sfn)
            distinct.append(l)
    print(f"Distinct SFNs to navigate: {len(distinct)}")
    for l in distinct:
        print(f"   {l['sfn']} | {l['nav_path']}")

    report = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cdp_endpoint": CDP_ENDPOINT,
        "environment": "PRD",
        "tenant": "QVMKX1703101517_PRD",
        "top_bar": dump.get("top_bar", []),
        "menus": dump.get("menus", []),
        "leaf_screens": leaf_screens,
        "leaf_screen_count": len(leaf_screens),
        "screens": [],
        "iframes": [],
    }

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        pages = ctx.pages
        page = pages[0] if pages else await ctx.new_page()
        await page.wait_for_load_state("domcontentloaded")

        for idx, entry in enumerate(distinct, 1):
            print(f"\n[{idx}/{len(distinct)}] {entry['sfn']} | {entry['nav_path']}")
            res = await capture_screen(page, entry)
            report["screens"].append(res)
            for fr in res.get("frames", []):
                report["iframes"].append({
                    "sfn": fr.get("sfn") or entry["sfn"],
                    "src": fr.get("src"),
                    "id": fr.get("id"),
                    "name": fr.get("name"),
                    "html_file": fr.get("html_file"),
                    "kind": fr.get("kind"),
                    "parent_sfn": fr.get("parent_sfn"),
                    "screen": entry["label"],
                    "nav_path": entry["nav_path"],
                })
            if res.get("error"):
                print(f"   ERROR: {res['error']}")
            # save incrementally
            DUMP_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

        # ---- Special: OSOBJA asset record + IPM Schedules (ppm) tab ----
        print("\n=== SPECIAL: OSOBJA asset record -> IPM Schedules (ppm) tab ===")
        ppm_info = await open_ipm_schedules(page)
        report["ppm_ipm_tab"] = ppm_info
        DUMP_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

        try:
            await browser.close()
        except Exception:
            pass

    DUMP_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\n=== DONE ===")
    print(f"Screens navigated: {len(report['screens'])}")
    print(f"Iframes captured: {len(report['iframes'])}")
    print(f"Written: {DUMP_PATH}")
    print(f"HTML dumps in: {SCREENS_DIR}")


async def open_ipm_schedules(page):
    """Read-only walk: OSOBJA assets list -> click asset row -> Expand Left ->
    IPM Schedules tab (ppm). Do NOT edit any row."""
    info = {"steps": [], "ppm_tab_found": False, "grid": None,
            "filter_fields": [], "edit_buttons": [], "save_buttons": [],
            "html_file": None}
    try:
        # Navigate to Equipment > Assets
        await navigate_to_path(page, ["Equipment", "Assets"])
        await settle(page)
        info["steps"].append("navigated to Equipment > Assets (OSOBJA list)")
        # find the OSOBJA iframe
        obj_frame = None
        for f in page.frames:
            if sfn_from_url(f.url) == "OSOBJA":
                obj_frame = f
                break
        if obj_frame is None:
            info["steps"].append("OSOBJA iframe not found")
            return info
        # click first asset row (first cell) to select it
        try:
            row = obj_frame.locator("tr.x-grid-row").first
            if await row.count():
                cell = row.locator("td.x-grid-cell").first
                await cell.click(timeout=8000)
                info["steps"].append("clicked first asset row")
                await settle(page)
        except Exception as e:
            info["steps"].append(f"click asset row failed: {e}")
        # Expand Left
        try:
            el = obj_frame.locator("a.uft-id-collapseleft").first
            if await el.count():
                await el.click(timeout=8000)
                info["steps"].append("clicked Expand Left")
                await settle(page)
        except Exception as e:
            info["steps"].append(f"Expand Left failed: {e}")
        # click IPM Schedules tab (uft-id-tab-ppm)
        try:
            pt = obj_frame.locator("[class*='uft-id-tab-ppm'], a.uft-id-tab-ppm").first
            if await pt.count():
                await pt.click(timeout=8000)
                info["steps"].append("clicked IPM Schedules tab (ppm)")
                info["ppm_tab_found"] = True
                await settle(page)
        except Exception as e:
            info["steps"].append(f"IPM tab click failed: {e}")
        # dump OSOBJA frame html (now showing ppm tab content)
        try:
            html = await obj_frame.content()
            info["html_file"] = "screens/OSOBJA_ipm_frame.html"
            (SCREENS_DIR / "OSOBJA_ipm_frame.html").write_text(html, encoding="utf-8")
            info["steps"].append("dumped OSOBJA frame (IPM tab) HTML")
        except Exception as e:
            info["steps"].append(f"dump OSOBJA frame failed: {e}")
        # detect grid, filter fields, buttons (read-only)
        try:
            grid = obj_frame.locator("div[id^='readonlygrid-']").first
            info["grid"] = await grid.count() > 0
        except Exception:
            info["grid"] = None
        # filter field names ff_*
        try:
            ff_inputs = obj_frame.locator("input[name^='ff_']")
            names = []
            for i in range(await ff_inputs.count()):
                nm = await ff_inputs.nth(i).get_attribute("name")
                if nm and nm not in names:
                    names.append(nm)
            info["filter_fields"] = names[:50]
        except Exception:
            info["filter_fields"] = []
        # edit/save buttons presence (read-only detection)
        for sel, key in [("a.uft-id-edit", "edit_buttons"),
                         ("a.uft-id-saverec", "save_buttons"),
                         ("a.uft-id-newrec", "add_buttons"),
                         ("a.uft-id-deleterec", "delete_buttons")]:
            try:
                info[key] = await obj_frame.locator(sel).count() > 0
            except Exception:
                info[key] = False
    except Exception as e:
        info["steps"].append(f"IPM flow error: {e}")
    return info


if __name__ == "__main__":
    asyncio.run(main())
