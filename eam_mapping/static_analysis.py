#!/usr/bin/env python3
"""
Static EAM mapping analysis using scrapling.
Reads dumped HTML files (no live EAM calls). Produces all *_map.json outputs.
"""
import json
import re
from pathlib import Path
from datetime import datetime, timezone

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"

# All HTML files we dumped (static files on disk, no live EAM needed)
HTML_FILES = {
    # Top level / shell
    "top_level": SCREENS_DIR / "top_level.html",
    "live_top_level": SCREENS_DIR / "live_top_level.html",
    # OSOBJA (Assets) frames
    "OSOBJA": SCREENS_DIR / "OSOBJA.html",
    "live_assets_OSOBJA": SCREENS_DIR / "live_assets_OSOBJA.html",
    "live_work_orders_OSOBJA": SCREENS_DIR / "live_work_orders_OSOBJA.html",
    # WSJOBS (Work Orders) frames
    "WSJOBS": SCREENS_DIR / "screen_WSJOBS.html",
    "live_work_orders_WSJOBS": SCREENS_DIR / "live_work_orders_WSJOBS.html",
    # Assets click frame
    "live_assets_unknown": SCREENS_DIR / "live_assets_unknown.html",
    "live_work_orders_unknown": SCREENS_DIR / "live_work_orders_unknown.html",
}


def load_html(name):
    path = HTML_FILES.get(name)
    if path and path.exists():
        return path.read_text(encoding="utf-8", errors="replace")
    return ""


from scrapling import Selector


def extract_from_html(html, label):
    """Use scrapling Selector to extract structure from an HTML string."""
    root = Selector(content=html)

    # Top bar / tab strips
    tabs = []
    for el in root.css("[role=tab]"):
        tabs.append({
            "label": el.css("::text").get("").strip(),
            "name": el.attrib.get("name"),
            "class": el.attrib.get("class"),
            "data_qtip": el.attrib.get("data-qtip"),
            "aria_owns": el.attrib.get("aria-owns"),
        })

    # Buttons
    buttons = []
    for el in root.css("button, a, [role=button], div.x-btn"):
        text = (el.css("::text").get("") or "").strip()
        qtip = el.attrib.get("data-qtip")
        cls = el.attrib.get("class", "")
        uft_match = re.findall(r"uft-id-\w+", cls)
        if text or qtip or uft_match:
            buttons.append({
                "text": text,
                "tooltip": qtip,
                "class": cls,
                "uft_ids": uft_match,
                "tag": el.tag,
            })

    # Input fields
    fields = []
    for el in root.css("input, select, textarea, [contenteditable='true']"):
        fields.append({
            "name": el.attrib.get("name"),
            "type": el.attrib.get("type", "text" if el.tag == "input" else el.tag),
            "label": el.attrib.get("aria-label") or el.attrib.get("data-qtip") or "",
            "placeholder": el.attrib.get("placeholder"),
            "readonly": el.attrib.get("readonly") is not None,
            "disabled": el.attrib.get("disabled") is not None,
            "tag": el.tag,
        })

    # Iframes
    iframes = []
    for el in root.css("iframe"):
        iframes.append({
            "src": el.attrib.get("src"),
            "id": el.attrib.get("id"),
            "name": el.attrib.get("name"),
        })

    # uft-id-tab codes
    tab_codes = re.findall(r"uft-id-tab-([a-zA-Z0-9]+)", html)

    # uft-id-gridrowaction codes (edit/save/cancel in grids)
    grid_actions = re.findall(r"uft-id-gridrowaction-(\w+)", html)

    return {
        "label": label,
        "html_bytes": len(html),
        "tabs": tabs,
        "buttons": buttons,
        "fields": fields,
        "iframes": iframes,
        "tab_codes_found": tab_codes,
        "grid_actions_found": grid_actions,
    }


def main():
    report = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "method": "static_scrapling_analysis",
        "screens": {},
        "top_bar": [],
        "all_buttons": [],
        "all_fields": [],
        "all_iframes": [],
        "all_tab_codes": [],
        "all_grid_actions": [],
    }

    for label, path in HTML_FILES.items():
        if not path.exists():
            continue
        html = path.read_text(encoding="utf-8", errors="replace")
        result = extract_from_html(html, label)
        report["screens"][label] = result
        report["top_bar"].extend(result["tabs"])
        report["all_buttons"].extend(result["buttons"])
        report["all_fields"].extend(result["fields"])
        report["all_iframes"].extend(result["iframes"])
        report["all_tab_codes"].extend(result["tab_codes_found"])
        report["all_grid_actions"].extend(result["grid_actions_found"])

    # Deduplicate
    seen_buttons = set()
    dedup_buttons = []
    for b in report["all_buttons"]:
        key = (b["text"], tuple(b.get("uft_ids", [])), b.get("tooltip"))
        if key not in seen_buttons:
            seen_buttons.add(key)
            dedup_buttons.append(b)
    report["all_buttons"] = dedup_buttons

    report["all_tab_codes"] = sorted(set(report["all_tab_codes"]))
    report["all_grid_actions"] = sorted(set(report["all_grid_actions"]))

    out = OUT_DIR / "static_analysis.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Static analysis complete: {out}")
    print(f"  Screens analyzed: {len(report['screens'])}")
    print(f"  Tabs found: {len(report['top_bar'])}")
    print(f"  Buttons found: {len(report['all_buttons'])}")
    print(f"  Fields found: {len(report['all_fields'])}")
    print(f"  Iframes found: {len(report['all_iframes'])}")
    print(f"  Tab codes: {report['all_tab_codes']}")
    print(f"  Grid actions: {report['all_grid_actions']}")


if __name__ == "__main__":
    main()
