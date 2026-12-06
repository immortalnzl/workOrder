#!/usr/bin/env python3
"""Agent 2 — Top Bar & Navigation Analyzer (EAM mapping, PRD).

Reads:
  navigation_dump.json   (Agent 1's live dump: top_bar + menus + screens)
  screens/top_level.html (top-level shell HTML, parsed with scrapling)

Writes:
  top_bar_map.json

No browser automation, no CDP, no EAM data writes. Read-only.
"""
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "top_bar_map.json"

ENVIRONMENT = "PRD"
TENANT = "QVMKX1703101517_PRD"


def clean_html_entities(text):
    if not text:
        return text
    return (
        text.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .strip()
    )


def parse_top_level_tabs(html_path):
    """Use scrapling Selector on the local top_level.html shell to confirm the
    top-bar tabs: label, active state, CSS class."""
    from scrapling import Selector

    html = html_path.read_text(encoding="utf-8")
    sel = Selector(html)
    tabs = []
    for t in sel.css(".x-tab"):
        label = clean_html_entities(t.get_all_text().strip())
        cls = t.attrib.get("class", "")
        tabs.append(
            {
                "label": label,
                "active": "x-tab-active" in cls,
                "css_class": cls or None,
                "tab_id": t.attrib.get("id"),
            }
        )
    # de-duplicate while preserving order (scrapling may match nested nodes)
    seen = set()
    uniq = []
    for tab in tabs:
        key = tab["label"]
        if key in seen:
            continue
        seen.add(key)
        uniq.append(tab)
    return uniq


def build_menu_item(item, module_path):
    """Recursively convert a dump menu item into the map shape."""
    label = clean_html_entities(item.get("label") or "")
    sfn = item.get("sfn")
    tooltip = item.get("tooltip")
    css_class = item.get("uft_id_class") or item.get("link_class")
    has_subitems = bool(item.get("has_subitems") or item.get("subitems") or item.get("items"))
    kids = item.get("subitems") or item.get("items") or []
    path = " > ".join(module_path + [label]) if label else " > ".join(module_path)

    subitems = [build_menu_item(k, module_path + [label]) for k in kids] if kids else []

    return {
        "label": label,
        "sfn": sfn,
        "tooltip": tooltip,
        "css_class": css_class,
        "has_subitems": has_subitems,
        "subitems": subitems,
        "path": path,
    }


def count_nodes(items):
    """Count every menu node (groups + leaves) recursively."""
    total = 0
    leaves = 0
    for it in items:
        total += 1
        if not it["has_subitems"]:
            leaves += 1
        if it["subitems"]:
            sub_total, sub_leaves = count_nodes(it["subitems"])
            total += sub_total
            leaves += sub_leaves
    return total, leaves


def main():
    dump = json.load(open(BASE / "navigation_dump.json", encoding="utf-8"))

    environment = dump.get("environment", ENVIRONMENT)
    tenant = dump.get("tenant", TENANT)

    # --- 1. Top bar tabs from navigation_dump.json, verified against
    # --- screens/top_level.html via scrapling
    html_tabs = parse_top_level_tabs(BASE / "screens" / "top_level.html")

    # screen lookup by exact screen name -> sfn, for resolving top tabs
    screens = dump.get("screens", [])
    screen_by_name = {}
    for s in screens:
        screen_by_name.setdefault(s.get("name"), s.get("sfn"))

    top_bar_tabs = []
    for entry in dump.get("top_bar", []):
        label = clean_html_entities(entry.get("label") or "")
        cls = entry.get("uft_id") or ""
        active = bool(entry.get("has_subitems")) is False and "x-tab-active" in cls
        # cross-check with scrapling-parsed shell
        shell = next((t for t in html_tabs if t["label"] == label), None)
        if shell is not None:
            active = shell["active"]
            cls = shell["css_class"] or cls
        # target screen: a top tab resolves when a screen shares its exact name
        target_screen = screen_by_name.get(label)
        top_bar_tabs.append(
            {
                "label": label,
                "active": active,
                "uft_id": cls or None,
                "tooltip": entry.get("tooltip"),
                "has_subitems": bool(entry.get("has_subitems")),
                "target_screen": target_screen,
            }
        )

    # --- 2. Masthead menus (7): Work, Materials, Equipment, Purchasing,
    # --- Operations, Administration, Vehicles (Vehicles = PRD-only)
    masthead_menus = []
    for entry in dump.get("menus", []):
        label = clean_html_entities(entry.get("label") or "")
        menu = {
            "label": label,
            "has_subitems": bool(entry.get("has_subitems") or entry.get("items")),
            "subitems": [
                build_menu_item(k, [label])
                for k in (entry.get("items") or entry.get("subitems") or [])
            ],
        }
        if label == "Vehicles":
            menu["prd_only"] = True
        masthead_menus.append(menu)

    # --- 3. Flat menu tree of leaf items
    module_from_path = {
        "Work": "Work",
        "Materials": "Materials",
        "Equipment": "Equipment",
        "Purchasing": "Purchasing",
        "Operations": "Operations",
        "Administration": "Administration",
        "Vehicles": "Vehicles",
    }

    menu_tree = []
    for menu in masthead_menus:
        module = menu["label"]
        for item in menu["subitems"]:
            path = item["path"]
            leaf_module = module_from_path.get(path.split(" > ")[0], module)
            if not item["has_subitems"]:
                menu_tree.append(
                    {
                        "path": path,
                        "label": item["label"],
                        "sfn": item["sfn"],
                        "url": None,
                        "tooltip": item["tooltip"],
                        "css_class": item["css_class"],
                        "has_subitems": False,
                        "module": leaf_module,
                    }
                )
            else:
                _flatten(item, leaf_module, menu_tree)

    # --- 4. Modules grouped by first nav_path segment
    modules = {}
    for s in screens:
        nav_path = s.get("nav_path") or ""
        mod = nav_path.split(" > ")[0] if nav_path else "Uncategorized"
        modules.setdefault(mod, []).append(s.get("name"))
    for mod in modules:
        modules[mod] = sorted(set(modules[mod]))

    # --- 5. Unresolved tabs (no target screen)
    unresolved_tabs = [t["label"] for t in top_bar_tabs if not t["target_screen"]]

    # --- 6. Note
    note = (
        "EAM reuses a single tab iframe whose SYSTEM_FUNCTION_NAME is stuck at "
        "SSRECV, so screen identity comes from each screen entry's sfn/nav_path/"
        "title (navigation_dump.json), not from iframe src. Tooltips (data-qtip) "
        "and URLs are null throughout: ExtJS masthead menus are built client-side "
        "on click and capture only href='#'; the top-level shell HTML contains no "
        "navigable menu URLs. Top tabs resolve to a screen when a screen of the "
        "same name exists (Assets->OSOBJA, PO Receipts->SSRECV, Parts->SSPART, "
        "Purchase Orders->PSPORD, Work Orders->WSJOBS); START CENTRE is the home "
        "dashboard (initpath BSSTRT) and the seven masthead menus are containers, "
        "so none of those resolve to a single screen. The Vehicles module and its "
        "FY28 Vehicle Replacement Plan dashboards (EWSWEB) are PRD-only content. "
        "77 screens were dumped across the 7 modules."
    )

    top_map = {
        "environment": environment,
        "tenant": tenant,
        "top_bar_tabs": top_bar_tabs,
        "masthead_menus": masthead_menus,
        "menu_tree": menu_tree,
        "modules": modules,
        "unresolved_tabs": unresolved_tabs,
        "note": note,
    }

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(top_map, f, indent=2, ensure_ascii=False)

    total_nodes, leaf_count = count_nodes([m for m in masthead_menus])
    print(f"menus found: {len(masthead_menus)} "
          f"([{', '.join(m['label'] for m in masthead_menus)}])")
    print(f"menu nodes total: {total_nodes} (leaf items: {leaf_count})")
    print(f"modules: {list(modules.keys())}")
    print(f"unresolved tabs: {unresolved_tabs}")
    print(f"output file: {OUT}")


def _flatten(item, module, out):
    for k in item.get("subitems") or []:
        if not k["has_subitems"]:
            out.append(
                {
                    "path": k["path"],
                    "label": k["label"],
                    "sfn": k["sfn"],
                    "url": None,
                    "tooltip": k["tooltip"],
                    "css_class": k["css_class"],
                    "has_subitems": False,
                    "module": module,
                }
            )
        else:
            _flatten(k, module, out)


if __name__ == "__main__":
    main()
