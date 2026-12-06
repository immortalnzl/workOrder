#!/usr/bin/env python3
"""Analyze IPM Schedules capture to find grid edit/save/cancel buttons."""
import json
import re
from pathlib import Path

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")

capture = json.loads((OUT_DIR / "ipm_grid_capture.json").read_text())

print("=== IPM SCHEDULES TAB - BUTTONS ===")
ipm_buttons = capture["buttons_per_screen"].get("ipm_schedules_tab", [])
for i, b in enumerate(ipm_buttons):
    text = b.get("text", "").strip()
    tooltip = b.get("tooltip") or ""
    uft_ids = b.get("uft_ids", [])
    tag = b.get("tag", "")

    # Filter for IPM/grid-related buttons
    is_ipm_related = any(k in (text + " " + tooltip + " " + " ".join(uft_ids)).lower()
                         for k in ["ipm", "pm", "edit", "save", "cancel", "delete", "new", "add", "row", "grid", "submit"])

    if is_ipm_related or i < 20:
        print(f"  [{i}] text={text!r} tooltip={tooltip!r} uft_ids={uft_ids} tag={tag} frame={b.get('frame_sfn')}")

print(f"\nTotal buttons: {len(ipm_buttons)}")

print("\n=== IPM SCHEDULES TAB - IPM-RELATED FIELDS ===")
ipm_fields = capture["fields_per_screen"].get("ipm_schedules_tab", [])
for f in ipm_fields:
    name = f.get("name", "")
    if any(k in name.lower() for k in ["ipm", "pm", "duedate", "due_date", "schedule", "perform", "period"]):
        print(f"  {name} (type={f['type']}, readonly={f['readonly']}, tag={f['tag']})")

print("\n=== ALL UNIQUE UFT-IDS IN IPM TAB ===")
all_uft = set()
for b in ipm_buttons:
    for u in b.get("uft_ids", []):
        all_uft.add(u)
for u in sorted(all_uft):
    print(f"  {u}")

print("\n=== GRID ROW ACTION BUTTONS (uft-id-gridrowaction-*) ===")
for b in ipm_buttons:
    for u in b.get("uft_ids", []):
        if "gridrowaction" in u:
            print(f"  text={b.get('text', '')!r} tooltip={b.get('tooltip')!r} uft_ids={b.get('uft_ids')}")

print("\n=== BUTTONS WITH 'Edit' in tooltip or text ===")
for b in ipm_buttons:
    t = (b.get("text", "") + " " + (b.get("tooltip") or "")).lower()
    if "edit" in t:
        print(f"  text={b.get('text', '')!r} tooltip={b.get('tooltip')!r} uft_ids={b.get('uft_ids')}")
