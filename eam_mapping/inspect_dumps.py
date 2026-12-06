#!/usr/bin/env python3
"""Inspect dumped HTML frames to understand structure."""
import json
import re
from pathlib import Path

d = Path("/home/kasm-user/Documents/workOrder/eam_mapping/screens")
for f in sorted(d.glob("ipm_*.html")):
    content = f.read_text(errors="replace")
    tabs = re.findall(r"uft-id-tab-([a-z]+)", content)
    grids = re.findall(r"readonlygrid-[^\"'\\s]+", content)
    collapseleft = "uft-id-collapseleft" in content
    collapseright = "uft-id-collapseright" in content
    print(f"{f.name}: {len(content):,} bytes")
    print(f"  tabs: {sorted(set(tabs))}")
    print(f"  grids: {len(grids)}")
    print(f"  collapseleft: {collapseleft}, collapseright: {collapseright}")
    # Check for IPM-related fields
    ipm_fields = re.findall(r"name=['\"]([^'\"]*ipm[^'\"]*)['\"]", content, re.IGNORECASE)
    if ipm_fields:
        print(f"  IPM fields: {ipm_fields[:10]}")
    print()
