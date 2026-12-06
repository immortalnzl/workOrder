#!/usr/bin/env python3
"""
Analyze dumped HTML for specific asset record sub-tabs using scrapling.
Usage: python analyze_tab.py <tab_label_1> <tab_label_2>
"""
import sys
import json
import re
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")

from scrapling import Selector

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"


def analyze_tab(tab_label):
    """Analyze a single tab's dumped HTML."""
    safe = tab_label.lower().replace(" ", "_").replace(".", "_")
    html_path = SCREENS_DIR / f"alltabs_tab_{safe}_OSOBJA.html"

    if not html_path.exists():
        return {
            "tab_label": tab_label,
            "error": f"HTML file not found: {html_path}",
        }

    html = html_path.read_text(encoding="utf-8", errors="replace")
    root = Selector(content=html)

    # Buttons
    buttons = []
    for el in root.css("button, a, [role=button], div.x-btn"):
        text = (el.css("::text").get("") or "").strip()
        qtip = el.attrib.get("data-qtip")
        cls = el.attrib.get("class", "")
        uft_ids = re.findall(r"uft-id-\w+", cls)
        if text or qtip or uft_ids:
            buttons.append({
                "text": text,
                "tooltip": qtip,
                "uft_ids": uft_ids,
                "tag": el.tag,
            })

    # Fields
    fields = []
    for el in root.css("input, select, textarea, [contenteditable='true']"):
        name = el.attrib.get("name")
        if not name:
            continue
        fields.append({
            "name": name,
            "type": el.attrib.get("type", "text" if el.tag == "input" else el.tag),
            "label": el.attrib.get("aria-label") or "",
            "placeholder": el.attrib.get("placeholder"),
            "readonly": el.attrib.get("readonly") is not None,
            "disabled": el.attrib.get("disabled") is not None,
            "tag": el.tag,
        })

    # Tab codes
    tab_codes = re.findall(r"uft-id-tab-([a-zA-Z0-9]+)", html)

    # Grids
    grids = root.css("div[id^='readonlygrid-']")

    # IPM-related fields
    ipm_fields = [f for f in fields if any(
        k in f["name"].lower()
        for k in ["ipm", "pm", "duedate", "due_date", "schedule", "perform", "period"]
    )]

    return {
        "tab_label": tab_label,
        "html_file": f"alltabs_tab_{safe}_OSOBJA.html",
        "html_bytes": len(html),
        "buttons": buttons,
        "fields": fields,
        "tab_codes": sorted(set(tab_codes)),
        "grid_count": len(grids),
        "ipm_related_fields": ipm_fields,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def main():
    labels = sys.argv[1:]
    if not labels:
        print("Usage: python analyze_tab.py <tab_label_1> [tab_label_2] ...")
        sys.exit(1)

    results = []
    for label in labels:
        print(f"Analyzing tab: {label}")
        result = analyze_tab(label)
        results.append(result)

        safe = label.lower().replace(" ", "_").replace(".", "_")
        out_path = OUT_DIR / f"tab_{safe}_analysis.json"
        out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"  Wrote {out_path}")
        if "error" not in result:
            print(f"  Buttons: {len(result['buttons'])}, Fields: {len(result['fields'])}, "
                  f"Grids: {result['grid_count']}, IPM fields: {len(result['ipm_related_fields'])}")
        else:
            print(f"  ERROR: {result['error']}")

    # Also write combined
    combined_path = OUT_DIR / "all_tabs_analysis.json"
    combined_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nCombined analysis written to {combined_path}")


if __name__ == "__main__":
    main()
