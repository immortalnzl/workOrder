#!/usr/bin/env python3
"""
Phase 1: Map top bar tabs + full main menu tree (all levels) over CDP.
Read-only: opens dropdowns and hovers to reveal sub-items; does NOT navigate.
Outputs navigation_dump.json (top_bar + menus + leaf_screens).
"""
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/eam_mapping/.venv/lib/python3.12/site-packages")

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"
OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"
SCREENS_DIR.mkdir(parents=True, exist_ok=True)

MAIN_MENUS = ["Work", "Materials", "Equipment", "Purchasing", "Operations", "Administration", "Vehicles"]
MAX_DEPTH = 5


async def clean_text(t):
    return re.sub(r"\s+", " ", (t or "").strip())


def sfn_from_class(cls):
    if not cls:
        return None
    m = re.search(r'uft-id-menuitem-([A-Za-z0-9_]+)-', cls)
    if m:
        tok = m.group(1)
        if tok.lower() == "menu":
            return None  # folder/category, not a real screen SFN
        return tok.upper()
    return None


async def read_items(container):
    """All x-menu-item descendants of one menu container (items are nested inside targetEl)."""
    items = []
    item_locs = container.locator("div.x-menu-item")
    n = await item_locs.count()
    for i in range(n):
        it = item_locs.nth(i)
        try:
            link = it.locator("a.x-menu-item-link").first
            text_el = it.locator("span.x-menu-item-text").first
            if await text_el.count():
                label = await clean_text(await text_el.inner_text())
            else:
                label = await clean_text(await it.inner_text())
            cls = await it.get_attribute("class") or ""
            link_cls = await link.get_attribute("class") or "" if await link.count() else ""
            tooltip = None
            if await link.count():
                tooltip = await link.get_attribute("data-qtip")
            if not tooltip:
                tooltip = await it.get_attribute("data-qtip")
            aria_owns = None
            aria_haspopup = None
            if await link.count():
                aria_owns = await link.get_attribute("aria-owns")
                aria_haspopup = await link.get_attribute("aria-haspopup")
            if not aria_owns:
                aria_owns = await it.get_attribute("aria-owns")
            if not aria_haspopup:
                aria_haspopup = await it.get_attribute("aria-haspopup")
            has_arrow = await it.locator("div.x-menu-item-arrow").count() > 0
            href = await link.get_attribute("href") if await link.count() else None
            sfn = sfn_from_class(cls + " " + link_cls)
            has_sub = bool(aria_owns) or aria_haspopup == "true" or has_arrow
            entry = {
                "label": label,
                "sfn": sfn,
                "tooltip": tooltip,
                "uft_id_class": cls.strip(),
                "link_class": link_cls.strip(),
                "href": href,
                "aria_owns": aria_owns,
                "aria_haspopup": aria_haspopup,
                "has_subitems": has_sub,
                "subitems": [],
            }
            items.append(entry)
        except Exception as e:
            items.append({"label": f"[ERROR item {i}: {e}]", "subitems": []})
    return items


async def open_main_menu(page, label):
    btn = page.locator(f"a.x-btn:has-text('{label}')").first
    if await btn.count() == 0:
        return None
    try:
        await btn.click(timeout=5000)
    except Exception:
        try:
            await btn.click(force=True, timeout=5000)
        except Exception as e:
            print(f"  [WARN] could not click menu '{label}': {e}")
            return None
    await asyncio.sleep(0.6)
    # find the now-visible menu container
    menus = page.locator("div.x-menu")
    for i in range(await menus.count()):
        m = menus.nth(i)
        try:
            if await m.is_visible():
                return m
        except Exception:
            continue
    return None


async def visible_menu_ids(page, exclude):
    ids = set()
    menus = page.locator("div.x-menu")
    for i in range(await menus.count()):
        m = menus.nth(i)
        try:
            if await m.is_visible():
                mid = await m.get_attribute("id")
                if mid and mid not in exclude:
                    ids.add(mid)
        except Exception:
            continue
    return ids


async def read_menu_tree(page, container, depth, path, exclude_ids):
    items = await read_items(container)
    if depth >= MAX_DEPTH:
        return items
    my_id = await container.get_attribute("id")
    snapshot = list(items)
    for entry in snapshot:
        if not entry.get("has_subitems"):
            continue
        # Re-locate this item within current container to hover it
        link = None
        try:
            its = container.locator("div.x-menu-item")
            for i in range(await its.count()):
                it = its.nth(i)
                text_el = it.locator("span.x-menu-item-text").first
                lab = await clean_text(await text_el.inner_text()) if await text_el.count() else await clean_text(await it.inner_text())
                if lab == entry["label"]:
                    link = it.locator("a.x-menu-item-link").first
                    break
        except Exception:
            link = None
        if link is None or await link.count() == 0:
            continue
        before = await visible_menu_ids(page, exclude_ids | ({my_id} if my_id else set()))
        try:
            await link.hover(timeout=3000)
        except Exception:
            continue
        await asyncio.sleep(0.9)
        after = await visible_menu_ids(page, exclude_ids | ({my_id} if my_id else set()))
        new_ids = after - before
        if not new_ids:
            continue
        sub_id = sorted(new_ids)[0]
        sub = page.locator(f"div.x-menu[id='{sub_id}']")
        if await sub.count() == 0:
            continue
        try:
            await sub.wait_for(state="visible", timeout=3000)
        except Exception:
            pass
        entry["subitems"] = await read_menu_tree(page, sub, depth + 1, path + [entry["label"]],
                                                 exclude_ids | {my_id, sub_id})
    return items


async def main():
    report = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cdp_endpoint": CDP_ENDPOINT,
        "environment": "PRD",
    }

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        pages = ctx.pages
        page = pages[0] if pages else await ctx.new_page()
        await page.wait_for_load_state("domcontentloaded")

        # ---- Top bar tabs ----
        top_bar = []
        tabs = page.get_by_role("tab")
        n_tabs = await tabs.count()
        print(f"TOP BAR TABS: {n_tabs}")
        for i in range(n_tabs):
            tab = tabs.nth(i)
            label = await clean_text(await tab.inner_text())
            cls = await tab.get_attribute("class") or ""
            tooltip = await tab.get_attribute("data-qtip")
            aria_owns = await tab.get_attribute("aria-owns")
            href = await tab.get_attribute("href")
            entry = {
                "label": label,
                "href": href,
                "tooltip": tooltip,
                "uft_id": cls.strip(),
                "aria_owns": aria_owns,
                "has_subitems": bool(aria_owns),
                "kind": "top_tab",
            }
            top_bar.append(entry)
            print(f"  TAB: {label!r} class={cls[:45]} tooltip={tooltip} owns={aria_owns}")

        # ---- Main menus (recursive tree) ----
        menus = []
        for mlabel in MAIN_MENUS:
            print(f"\n=== Opening menu: {mlabel} ===")
            await close_all_menus(page)
            menu_container = await open_main_menu(page, mlabel)
            if menu_container is None:
                print(f"  [WARN] no menu opened for {mlabel}")
                continue
            my_id = await menu_container.get_attribute("id")
            items = await read_menu_tree(page, menu_container, 0, [mlabel], {my_id} if my_id else set())
            menus.append({"label": mlabel, "items": items})
            top_bar.append({
                "label": mlabel,
                "href": None,
                "tooltip": None,
                "uft_id": None,
                "aria_owns": None,
                "has_subitems": True,
                "kind": "main_menu",
            })
            print(f"  MENU {mlabel}: {len(items)} top items")
            await close_all_menus(page)

        report["top_bar"] = top_bar
        report["menus"] = menus

        # Collect distinct leaves (real sfn, no subitems)
        leaves = []
        seen = set()

        def collect(item_list, path):
            for it in item_list:
                if it.get("sfn") and not it.get("has_subitems"):
                    key = (it["sfn"], it["label"])
                    if key not in seen:
                        seen.add(key)
                        leaves.append({**it, "nav_path": " > ".join(path + [it["label"]])})
                if it.get("subitems"):
                    collect(it["subitems"], path + [it.get("label", "")])

        for mn in menus:
            collect(mn["items"], [mn["label"]])

        report["leaf_screens"] = leaves
        report["leaf_screen_count"] = len(leaves)
        report["top_tab_count"] = len(top_bar)
        report["menu_count"] = len(menus)

        print(f"\n=== SUMMARY ===")
        print(f"Top bar entries: {len(top_bar)}")
        print(f"Menus: {len(menus)}")
        print(f"Distinct leaf screens: {len(leaves)}")
        for l in leaves:
            print(f"   LEAF: {l['label']!r} sfn={l['sfn']} path={l['nav_path']}")

        (OUT_DIR / "navigation_dump.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nPhase 1 dump written to {OUT_DIR / 'navigation_dump.json'}")

        try:
            await browser.close()
        except Exception:
            pass


async def close_all_menus(page):
    try:
        await page.keyboard.press("Escape")
    except Exception:
        pass
    await asyncio.sleep(0.2)


if __name__ == "__main__":
    asyncio.run(main())
