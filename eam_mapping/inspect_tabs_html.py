#!/usr/bin/env python3
"""Inspect existing OSOBJA HTML dumps for tab structure and any rendered content."""
import re
from pathlib import Path

d = Path("/home/kasm-user/Documents/workOrder/eam_mapping/screens")

files = [
    "alltabs_assets_screen_OSOBJA.html",
    "alltabs_asset_record_opened_OSOBJA.html",
    "ipm_assets_screen_OSOBJA.html",
    "live_assets_OSOBJA.html",
]

for fname in files:
    fpath = d / fname
    if not fpath.exists():
        print(f"MISSING: {fname}")
        continue
    content = fpath.read_text(errors="replace")
    tabs = re.findall(r"uft-id-tab-([a-z]+)", content)
    # Check for tab content containers
    grid_count = len(re.findall(r"readonlygrid-[^\"'\\s]+", content))
    # Check for input fields
    inputs = re.findall(r"name=['\"]([^'\"]+)['\"]", content)
    ipm_inputs = [i for i in inputs if any(k in i.lower() for k in ["ipm", "pm", "due", "period", "schedule"])]
    print(f"\n=== {fname} ({len(content):,} bytes) ===")
    print(f"  Tab codes found: {sorted(set(tabs))}")
    print(f"  Grid containers: {grid_count}")
    print(f"  Total named inputs: {len(inputs)}")
    if ipm_inputs:
        print(f"  IPM-related inputs: {ipm_inputs[:20]}")
    # Check for specific tab content markers
    for code in ["cmt", "evt", "pas", "cst", "wty", "matl", "stc", "doc", "ut1", "xer"]:
        if f"uft-id-tab-{code}" in content:
            # Check if this tab's content area has any inputs
            pass
