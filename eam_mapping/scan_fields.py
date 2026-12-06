#!/usr/bin/env python3
"""Agent 5 — Enterable Field Scanner.

Scrapes every screens/*.html (local files only) with scrapling Selector and
produces field_map.json grouping all <input>/<select>/<textarea>/
[contenteditable="true"] fields by screen SFN derived from the filename.

Read-only: no browser automation, no CDP, no EAM data writes.
"""
import glob
import json
import os
import re

from scrapling import Selector

SCREENS_DIR = "screens"
OUTPUT = "field_map.json"
ENVIRONMENT = "PRD"
TENANT = "QVMKX1703101517_PRD"

# ExtJS specialized input ids that behave as dropdowns / lookups / dates.
DROPDOWN_ID_TOKENS = ("combobox", "lovfield", "picktrigger")
DATE_ID_TOKENS = ("uxdate", "uxdatetime", "datefield")


def derive_screen_sfn(filename):
    """Derive screen SFN from a screens/*.html filename."""
    name = filename
    if name.endswith(".html"):
        name = name[: -len(".html")]
    # frame captures: <sfn>_<N>_frame  or  <sfn>_ipm_frame
    m = re.match(r"^(.+)_frame$", name)
    if m:
        sfn = m.group(1)
        sfn = re.sub(r"_\d+$", "", sfn)
        return sfn
    # frame_<sfn>
    m = re.match(r"^frame_(.+)$", name)
    if m:
        return m.group(1)
    # alltabs*/ipm*/live_* captures end with _<SCREEN>
    if name.startswith(("alltabs", "ipm_", "live_")):
        return name.rsplit("_", 1)[-1]
    return name


def field_type_for(tag, input_type, elem_id):
    tag = tag.lower()
    if tag == "select":
        return "select"
    if tag == "textarea":
        return "textarea"
    if tag == "[contenteditable]":
        return "contenteditable"
    if tag == "input":
        t = (input_type or "text").lower()
        if t == "checkbox":
            return "checkbox"
        if t == "date":
            return "date"
        return "text"
    return "text"


def is_date_field(tag, input_type, name, elem_id, cls):
    if (input_type or "").lower() == "date":
        return True
    haystack = " ".join([name or "", elem_id or "", cls or ""]).lower()
    return any(tok in haystack for tok in ("date", "datetime"))


def is_dropdown(tag, input_type, elem_id):
    if tag.lower() == "select":
        return True
    lid = (elem_id or "").lower()
    return any(tok in lid for tok in DROPDOWN_ID_TOKENS)


def extract_label(sel, elem, label_map):
    # 1. associated <label for="inputElId">
    elem_id = elem.attrib.get("id")
    if elem_id and elem_id in label_map:
        return label_map[elem_id]
    # 2. aria-label
    aria = elem.attrib.get("aria-label")
    if aria:
        return aria
    # 3. data-qtip tooltip
    qtip = elem.attrib.get("data-qtip")
    if qtip:
        return qtip
    return None


def scan_file(path):
    """Return list of field records for one HTML file."""
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        html = f.read()
    if not html.strip():
        return []
    sel = Selector(html)

    # Build label map: for-attribute -> label text
    label_map = {}
    for lb in sel.css("label"):
        for_attr = lb.attrib.get("for")
        if for_attr:
            txt = (lb.get_all_text() or "").strip()
            label_map[for_attr] = txt or None

    fields = []
    # Match input, select, textarea, and contenteditable elements.
    for el in sel.css("input, select, textarea, [contenteditable='true']"):
        tag = el.tag.lower()
        name = el.attrib.get("name")
        elem_id = el.attrib.get("id")
        input_type = el.attrib.get("type") if tag == "input" else None
        placeholder = el.attrib.get("placeholder")
        cls = el.attrib.get("class", "")

        readonly = bool(el.attrib.get("readonly"))
        disabled = bool(el.attrib.get("disabled"))
        hidden = (input_type or "").lower() == "hidden" or "x-form-hidden-field" in cls
        display_none = "display:none" in (el.attrib.get("style") or "").replace(" ", "")

        ftype = field_type_for(tag, input_type, elem_id)
        writable = not (readonly or disabled or hidden or display_none)

        fields.append(
            {
                "field_name": name,
                "field_type": ftype,
                "input_type": input_type,
                "label": extract_label(sel, el, label_map),
                "placeholder": placeholder or None,
                "readonly": readonly,
                "disabled": disabled,
                "writable": writable,
                "is_date_field": is_date_field(tag, input_type, name, elem_id, cls),
                "is_dropdown": is_dropdown(tag, input_type, elem_id),
            }
        )
    return fields


def main():
    files = sorted(glob.glob(os.path.join(SCREENS_DIR, "*.html")))
    by_screen = {}
    all_fields = []
    scanned = 0
    for path in files:
        scanned += 1
        rel = path
        sfn = derive_screen_sfn(os.path.basename(path))
        fields = scan_file(path)
        for f in fields:
            record = {
                "screen_sfn": sfn,
                "html_file": rel,
            }
            record.update(f)
            all_fields.append(record)
            by_screen.setdefault(sfn, []).append(record)

    # Deduplicate within each screen by field_name so the map lists each
    # enterable field once per screen. Prefer the canonical per-screen iframe
    # dump (*_frame.html) as the source html_file when duplicates exist.
    deduped_by_screen = {}
    all_fields_deduped = []
    for sfn, records in by_screen.items():
        frame_first = sorted(
            records, key=lambda r: not r["html_file"].endswith("_frame.html")
        )
        seen = set()
        kept = []
        for r in frame_first:
            nm = r["field_name"]
            key = nm if nm is not None else id(r)
            if key in seen:
                continue
            seen.add(key)
            kept.append(r)
            all_fields_deduped.append(r)
        deduped_by_screen[sfn] = kept

    writable = [f for f in all_fields_deduped if f["writable"]]
    date_fields = [f for f in all_fields_deduped if f["is_date_field"]]
    dropdown_fields = [f for f in all_fields_deduped if f["is_dropdown"]]

    # Top screens by field count
    top_screens = sorted(
        deduped_by_screen.items(), key=lambda kv: len(kv[1]), reverse=True
    )[:10]

    field_map = {
        "environment": ENVIRONMENT,
        "tenant": TENANT,
        "total_html_files_scanned": scanned,
        "total_fields_found": len(all_fields_deduped),
        "writable_fields_count": len(writable),
        "fields_by_screen": deduped_by_screen,
        "writable_fields": writable,
        "date_fields": date_fields,
        "dropdown_fields": dropdown_fields,
        "note": "Scraped with scrapling Selector from local screens/*.html (PRD). "
        "Label text is rendered dynamically by ExtJS and is often absent from the "
        "static dump; where unavailable, label is null. Screen SFN derived from filename.",
    }

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(field_map, f, indent=2, ensure_ascii=False)

    print("SCAN COMPLETE")
    print(f"files scanned : {scanned}")
    print(f"fields found  : {len(all_fields_deduped)} (unique per screen)")
    print(f"writable      : {len(writable)}")
    print(f"date fields   : {len(date_fields)}")
    print(f"dropdowns     : {len(dropdown_fields)}")
    print(f"output        : {OUTPUT}")
    print("top screens by field count:")
    for sfn, fs in top_screens:
        w = sum(1 for f in fs if f["writable"])
        print(f"  {sfn:14s} fields={len(fs):4d} writable={w:4d}  ({fs[0]['html_file'] if fs else ''})")


if __name__ == "__main__":
    main()
