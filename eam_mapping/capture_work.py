#!/usr/bin/env python3
"""Capture the Work menu subtree and merge into navigation_dump.json."""
import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/eam_mapping/.venv/lib/python3.12/site-packages")
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/eam_mapping")
from map_menus import (open_main_menu, read_menu_tree, close_all_menus, MAX_DEPTH)
from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"
OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0]
        page = ctx.pages[0]
        await page.wait_for_load_state("domcontentloaded")
        await close_all_menus(page)
        print("=== Opening menu: Work ===")
        menu_container = await open_main_menu(page, "Work")
        if menu_container is None:
            print("[WARN] Work menu did not open")
            await browser.close()
            return
        my_id = await menu_container.get_attribute("id")
        items = await read_menu_tree(page, menu_container, 0, ["Work"], {my_id} if my_id else set())
        print(f"Work menu: {len(items)} top items")
        # print tree
        def show(it, depth=0):
            print("  "*depth + f"- {it['label']!r} sfn={it.get('sfn')} sub={it.get('has_subitems')}")
            for s in it.get("subitems", []):
                show(s, depth+1)
        for it in items:
            show(it)
        # collect leaves
        leaves=[]
        def collect(it, path):
            if it.get("sfn") and not it.get("has_subitems"):
                leaves.append({**it, "nav_path": " > ".join(path+[it["label"]])})
            for s in it.get("subitems",[]):
                collect(s, path+[it.get("label","")])
        for it in items:
            collect(it, ["Work"])
        print(f"Work leaves: {len(leaves)}")
        for l in leaves:
            print("   ", l["nav_path"], "|", l["sfn"])
        await close_all_menus(page)
        # Merge into navigation_dump.json
        dump_path = OUT_DIR / "navigation_dump.json"
        d = json.loads(dump_path.read_text())
        # add Work to top_bar if not present
        if not any(t.get("label")=="Work" for t in d.get("top_bar",[])):
            d["top_bar"].append({
                "label":"Work","href":None,"tooltip":None,"uft_id":None,
                "aria_owns":None,"has_subitems":True,"kind":"main_menu"})
        # add Work menu
        d.setdefault("menus",[]).append({"label":"Work","items":items})
        # merge leaves (dedupe)
        existing={(l["sfn"],l["label"]) for l in d.get("leaf_screens",[])}
        for l in leaves:
            key=(l["sfn"],l["label"])
            if key not in existing:
                d.setdefault("leaf_screens",[]).append(l)
                existing.add(key)
        d["leaf_screen_count"]=len(d.get("leaf_screens",[]))
        d["menu_count"]=len(d.get("menus",[]))
        dump_path.write_text(json.dumps(d, indent=2), encoding="utf-8")
        print(f"\nMerged. Total leaves now: {d['leaf_screen_count']}")
        try: await browser.close()
        except Exception: pass

asyncio.run(main())
