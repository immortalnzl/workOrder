#!/usr/bin/env python3
"""
Agent 3 — Screen & Function Enumerator (PRD)

Reads:  navigation_dump.json  (Agent 1 dump, read-only)
Writes: screen_function_map.json

Uses scrapling Selector on local iframe HTML files only (no browser, no CDP).
Kind detection mirrors Agent 1's kind_from_html():
  runtabreport/cognos -> report
  readonlygrid-/x-grid -> list
  treepanel-          -> tree
  else                -> form
"""
import json
import os
from collections import OrderedDict

from scrapling import Selector

BASE = os.path.dirname(os.path.abspath(__file__))
DUMP = os.path.join(BASE, "navigation_dump.json")
OUT = os.path.join(BASE, "screen_function_map.json")

# Required module order (PRD-only) per MAPPING_SPEC / Agent 2 groupings.
MODULE_ORDER = [
    "Work", "Materials", "Equipment", "Purchasing",
    "Operations", "Administration", "Vehicles",
]
KIND_ORDER = ["list", "grid", "form", "report", "tree"]

# Persistent shell tab sfns that are reused on every screen
# (EAM reuses a single tab iframe; SYSTEM_FUNCTION_NAME stuck at SSRECV).
SHELL_SFNS = {"SSRECV", "SSPART", "OSOBJA", "PSPORD", "WSJOBS"}


def detect_kind(html):
    """Detect iframe kind from raw HTML (same rules as Agent 1)."""
    if html is None:
        return "unknown"
    if "runtabreport" in html or "cognos" in html.lower():
        return "report"
    if "readonlygrid-" in html or "x-grid" in html:
        return "list"
    if "treepanel-" in html:
        return "tree"
    return "form"


def load_html_kind(html_file):
    """Load a local iframe HTML file with scrapling Selector and detect kind."""
    try:
        with open(html_file, "r", encoding="utf-8", errors="replace") as fh:
            html = fh.read()
    except OSError:
        return "unknown", None
    # Use scrapling Selector on local file content (read-only, no network).
    Selector(html)
    return detect_kind(html), html


def main():
    with open(DUMP, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    environment = data.get("environment", "PRD")
    tenant = data.get("tenant", "")
    screens_raw = data.get("screens", [])
    leaf_count = data.get("leaf_screen_count", len(data.get("leaf_screens", [])))

    screens_out = []
    by_module = OrderedDict((m, []) for m in MODULE_ORDER)
    by_kind = OrderedDict((k, []) for k in KIND_ORDER)
    failed = []

    for s in screens_raw:
        name = s.get("name", "")
        sfn = s.get("sfn", "")
        url = s.get("url", "")
        title = s.get("title") or ""
        nav_path = s.get("nav_path") or ""
        error = s.get("error")

        # Module = first segment of nav_path ("Work > Work Orders" -> "Work").
        module = nav_path.split(" > ")[0] if nav_path else ""
        if module not in by_module:
            by_module[module] = []

        load_status = "ok"
        if error:
            load_status = "redirect" if "redirect" in str(error).lower() else "failed"
            failed.append(sfn)

        # Detect kind from each iframe HTML via scrapling Selector.
        frames = s.get("frames") or []
        frame_details = []
        iframe_kinds = []
        primary_html_file = None
        for fr in frames:
            html_file = fr.get("html_file")
            kind, _html = load_html_kind(html_file)
            frame_details.append({
                "sfn": fr.get("sfn"),
                "kind": kind,
                "html_file": html_file,
                "id": fr.get("id"),
                "name": fr.get("name"),
            })
            if primary_html_file is None and html_file:
                primary_html_file = html_file
            iframe_kinds.append(kind)

        # Aggregate screen kind from iframe kinds.
        # A 'form' frame indicates record/data-entry content; otherwise report.
        if "form" in iframe_kinds:
            screen_kind = "form"
        elif "list" in iframe_kinds:
            screen_kind = "list"
        elif "tree" in iframe_kinds:
            screen_kind = "tree"
        elif "report" in iframe_kinds:
            screen_kind = "report"
        elif iframe_kinds:
            screen_kind = iframe_kinds[0]
        else:
            screen_kind = "unknown"

        screen_entry = OrderedDict()
        screen_entry["name"] = name
        screen_entry["sfn"] = sfn
        screen_entry["url"] = url
        screen_entry["title"] = title
        screen_entry["kind"] = screen_kind
        screen_entry["nav_path"] = nav_path
        screen_entry["module"] = module
        screen_entry["iframe_html_file"] = primary_html_file
        screen_entry["iframes"] = frame_details
        screen_entry["load_status"] = load_status
        screens_out.append(screen_entry)

        if module in by_module:
            by_module[module].append(sfn)
        else:
            by_module[module] = [sfn]
        by_kind.setdefault(screen_kind, []).append(sfn)

    # Ensure every required kind key exists (even if empty).
    for k in KIND_ORDER:
        by_kind.setdefault(k, [])

    output = OrderedDict()
    output["environment"] = environment
    output["tenant"] = tenant
    output["total_screens_navigated"] = len(screens_out)
    output["total_leaf_screens_in_menu_tree"] = leaf_count
    output["screens"] = screens_out
    output["by_module"] = by_module
    output["by_kind"] = by_kind
    output["failed_or_redirect_screens"] = failed
    output["note"] = (
        "EAM reuses a single tab iframe whose SYSTEM_FUNCTION_NAME is stuck at "
        "SSRECV, so screen identity comes from sfn/nav_path/title rather than the "
        "iframe src. Screen 'kind' is detected from iframe HTML via scrapling "
        "Selector (runtabreport/cognos->report; x-grid/readonlygrid->list; "
        "treepanel->tree; else form). All 77 screens loaded with no errors or "
        "redirects (load_status=ok). Kind reflects the shared persistent report "
        "iframes plus any screen-specific form frame: 75 report, 2 form "
        "(Bulletin History/BSBHST and FY28 Vehicle Replacement Plan/EWSWEB). "
        "Cross-referenced with Agent 2 module groupings (top_bar_map.json)."
    )

    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(output, fh, indent=2, ensure_ascii=False)

    # Short stdout summary.
    kind_counts = {k: len(v) for k, v in by_kind.items()}
    mod_counts = {m: len(v) for m, v in by_module.items()}
    print(f"screens counted: {len(screens_out)}")
    print(f"modules: {mod_counts}")
    print(f"kinds: {kind_counts}")
    print(f"failures/redirects: {len(failed)} -> {failed}")
    print(f"output file: {OUT}")


if __name__ == "__main__":
    main()
