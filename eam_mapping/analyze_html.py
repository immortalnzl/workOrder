#!/usr/bin/env python3
"""
Analyze captured EAM HTML files using scrapling.
Produces top_bar_map.json, screen_function_map.json, iframe_map.json,
field_map.json, tab_structure_map.json, button_action_map.json.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")

from scrapling import Selector

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"


def load_html(name):
    path = SCREENS_DIR / name
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def clean_text(t):
    if t is None:
        return ""
    return re.sub(r"\s+", " ", str(t)).strip()


def get_text(el):
    try:
        t = el.text()
        return clean_text(t)
    except Exception:
        return ""


def get_attr(el, name):
    try:
        return el.attributes.get(name)
    except Exception:
        return None


def extract_sfn(text):
    m = re.search(r"SYSTEM_FUNCTION_NAME=([^&\"\']+)", text)
    return m.group(1) if m else None


# ============================================================
# Load HTML files
# ============================================================
html_files = {
    "OSOBJA": load_html("OSOBJA.html"),
    "WSJOBS": load_html("screen_WSJOBS.html"),
    "TOP_LEVEL": load_html("frame_top_level.html"),
}

print("Loaded HTML files:")
for name, html in html_files.items():
    if html:
        print(f"  {name}: {len(html)} chars")
    else:
        print(f"  {name}: NOT FOUND")

# ============================================================
# Agent 2: Top Bar & Navigation Analyzer
# ============================================================
print("\n" + "=" * 60)
print("Agent 2: Top Bar & Navigation Analysis")
print("=" * 60)

top_bar_map = {"top_level_tabs": [], "modules": {}, "unresolved_tabs": []}

for name, html in html_files.items():
    if not html:
        continue
    sel = Selector(html)
    tabs = sel.css("[role=tab]")
    try:
        tab_list = tabs.all()
    except Exception:
        tab_list = []

    for tab in tab_list:
        label = get_text(tab)
        if not label:
            continue
        cls = get_attr(tab, "class") or ""
        qtip = get_attr(tab, "data-qtip")
        name_attr = get_attr(tab, "name")

        entry = {
            "label": label,
            "class": cls,
            "tooltip": qtip,
            "name": name_attr,
            "source_file": name,
        }
        top_bar_map["top_level_tabs"].append(entry)
        print(f"  Tab: {label} (qtip={qtip})")

# Group by module
for tab in top_bar_map["top_level_tabs"]:
    label = tab["label"].lower()
    if "asset" in label:
        module = "Assets"
    elif "work order" in label:
        module = "Work Orders"
    elif "part" in label:
        module = "Parts"
    elif "purchase" in label or "po " in label:
        module = "Procurement"
    elif "start" in label:
        module = "Start Centre"
    else:
        module = "Other"
    top_bar_map["modules"].setdefault(module, []).append(tab["label"])

print(f"\nModules: {list(top_bar_map['modules'].keys())}")

with open(OUT_DIR / "top_bar_map.json", "w") as f:
    json.dump(top_bar_map, f, indent=2)
print("Wrote top_bar_map.json")

# ============================================================
# Agent 3: Screen & Function Enumerator
# ============================================================
print("\n" + "=" * 60)
print("Agent 3: Screen & Function Enumeration")
print("=" * 60)

screen_map = {"screens": []}

for name, html in html_files.items():
    if not html:
        continue
    sfn = extract_sfn(html)
    if not sfn:
        sfn = name

    sel = Selector(html)
    title_els = sel.css(".pagetitle, .recordtitle, h1, h2")
    try:
        title_list = title_els.all()
    except Exception:
        title_list = []
    title = get_text(title_list[0]) if title_list else ""

    has_grid = bool(sel.css("div.x-grid, div[id^='readonlygrid-']"))
    has_tabs = bool(sel.css("[role=tab]"))
    has_form = bool(sel.css("form, input[name]"))

    screen_type = "unknown"
    if has_grid and has_tabs:
        screen_type = "grid_with_tabs"
    elif has_grid:
        screen_type = "grid"
    elif has_form:
        screen_type = "form"

    screen_entry = {
        "name": name,
        "sfn": sfn,
        "title": title,
        "type": screen_type,
        "source_file": name,
        "has_grid": has_grid,
        "has_tabs": has_tabs,
        "has_form": has_form,
        "html_size": len(html),
    }
    screen_map["screens"].append(screen_entry)
    print(f"  Screen: {name} (sfn={sfn}, type={screen_type}, title={title[:50]})")

with open(OUT_DIR / "screen_function_map.json", "w") as f:
    json.dump(screen_map, f, indent=2)
print("Wrote screen_function_map.json")

# ============================================================
# Agent 4: Iframe & Frame Scanner
# ============================================================
print("\n" + "=" * 60)
print("Agent 4: Iframe & Frame Analysis")
print("=" * 60)

iframe_map = {"iframes": []}

for name, html in html_files.items():
    if not html:
        continue
    sel = Selector(html)

    # Standard iframe elements
    iframes = sel.css("iframe")
    try:
        iframe_list = iframes.all()
    except Exception:
        iframe_list = []

    for iframe in iframe_list:
        src = get_attr(iframe, "src") or ""
        iframe_entry = {
            "src": src,
            "id": get_attr(iframe, "id") or "",
            "name": get_attr(iframe, "name") or "",
            "sfn": extract_sfn(src),
            "source_file": name,
        }
        iframe_map["iframes"].append(iframe_entry)
        print(f"  Iframe in {name}: src={src[:60]} id={iframe_entry['id']} sfn={iframe_entry['sfn']}")

    # ExtJS tab iframes (uxtabiframe pattern)
    tab_iframes = sel.css("[name^='uxtabiframe-'], [id^='uxtabiframe-']")
    try:
        tab_list2 = tab_iframes.all()
    except Exception:
        tab_list2 = []

    for ti in tab_list2:
        iframe_entry = {
            "src": get_attr(ti, "src") or "",
            "id": get_attr(ti, "id") or "",
            "name": get_attr(ti, "name") or "",
            "sfn": extract_sfn(get_attr(ti, "src") or ""),
            "source_file": name,
            "type": "extjs_tab_iframe",
        }
        iframe_map["iframes"].append(iframe_entry)
        print(f"  ExtJS iframe in {name}: id={iframe_entry['id']} name={iframe_entry['name']}")

with open(OUT_DIR / "iframe_map.json", "w") as f:
    json.dump(iframe_map, f, indent=2)
print("Wrote iframe_map.json")

# ============================================================
# Agent 5: Enterable Field Scanner
# ============================================================
print("\n" + "=" * 60)
print("Agent 5: Enterable Field Scanner")
print("=" * 60)

field_map = {"fields": []}

for name, html in html_files.items():
    if not html:
        continue
    sfn = extract_sfn(html) or name
    sel = Selector(html)

    # Find all input, select, textarea, contenteditable elements
    field_selectors = "input, select, textarea, [contenteditable='true']"
    fields = sel.css(field_selectors)
    try:
        field_list = fields.all()
    except Exception:
        field_list = []

    for field in field_list:
        tag = get_attr(field, "tag_name") or field.name if hasattr(field, 'name') else 'unknown'
        field_type = get_attr(field, "type") or "text"
        field_name = get_attr(field, "name") or ""
        field_id = get_attr(field, "id") or ""
        placeholder = get_attr(field, "placeholder") or ""
        readonly = get_attr(field, "readonly") is not None
        disabled = get_attr(field, "disabled") is not None
        qtip = get_attr(field, "data-qtip")

        # Try to find associated label
        label_text = ""
        if field_id:
            label_el = sel.css(f"label[for='{field_id}']")
            try:
                label_list = label_el.all()
            except Exception:
                label_list = []
            if label_list:
                label_text = get_text(label_list[0])

        field_entry = {
            "tag": tag,
            "type": field_type,
            "name": field_name,
            "id": field_id,
            "label": label_text,
            "placeholder": placeholder,
            "tooltip": qtip,
            "readonly": readonly,
            "disabled": disabled,
            "sfn": sfn,
            "source_file": name,
            "enterable": not readonly and not disabled and field_type != "hidden",
        }
        field_map["fields"].append(field_entry)

        if field_entry["enterable"]:
            print(f"  Field: {field_name or field_id} (type={field_type}, label={label_text[:40]})")

print(f"\nTotal fields: {len(field_map['fields'])}, Enterable: {sum(1 for f in field_map['fields'] if f['enterable'])}")

with open(OUT_DIR / "field_map.json", "w") as f:
    json.dump(field_map, f, indent=2)
print("Wrote field_map.json")

# ============================================================
# Agent 6: Tab Structure Mapper
# ============================================================
print("\n" + "=" * 60)
print("Agent 6: Tab Structure Mapper")
print("=" * 60)

tab_map = {"tab_structures": []}

for name, html in html_files.items():
    if not html:
        continue
    sfn = extract_sfn(html) or name
    sel = Selector(html)

    tabs = sel.css("[role=tab]")
    try:
        tab_list = tabs.all()
    except Exception:
        tab_list = []

    tabs_info = []
    for tab in tab_list:
        label = get_text(tab)
        cls = get_attr(tab, "class") or ""
        # Extract tab code from uft-id-tab-<code>
        tab_code = ""
        m = re.search(r"uft-id-tab-(\w+)", cls)
        if m:
            tab_code = m.group(1)

        tabs_info.append({
            "label": label,
            "code": tab_code,
            "class": cls,
        })

    if tabs_info:
        tab_entry = {
            "screen": name,
            "sfn": sfn,
            "tabs": tabs_info,
        }
        tab_map["tab_structures"].append(tab_entry)
        print(f"  Screen {name} ({sfn}): {len(tabs_info)} tabs")
        for t in tabs_info:
            print(f"    - {t['label']} (code={t['code']})")

with open(OUT_DIR / "tab_structure_map.json", "w") as f:
    json.dump(tab_map, f, indent=2)
print("Wrote tab_structure_map.json")

# ============================================================
# Agent 7: Button & Action Scanner
# ============================================================
print("\n" + "=" * 60)
print("Agent 7: Button & Action Scanner")
print("=" * 60)

button_map = {"buttons": []}

for name, html in html_files.items():
    if not html:
        continue
    sfn = extract_sfn(html) or name
    sel = Selector(html)

    button_selectors = "button, [role=button], a.x-btn, div.x-btn, .x-btn-icon-el"
    buttons = sel.css(button_selectors)
    try:
        button_list = buttons.all()
    except Exception:
        button_list = []

    for btn in button_list:
        label = get_text(btn)
        cls = get_attr(btn, "class") or ""
        qtip = get_attr(btn, "data-qtip")
        href = get_attr(btn, "href")

        # Determine likely action
        action = "unknown"
        label_lower = label.lower()
        qtip_lower = (qtip or "").lower()
        cls_lower = cls.lower()

        if "save" in label_lower or "save" in qtip_lower or "uft-id-save" in cls_lower or "uft-id-savere" in cls_lower:
            action = "save"
        elif "cancel" in label_lower or "cancel" in qtip_lower or "uft-id-cancel" in cls_lower:
            action = "cancel"
        elif "edit" in label_lower or "edit" in qtip_lower or "uft-id-edit" in cls_lower:
            action = "edit"
        elif "delete" in label_lower or "delete" in qtip_lower or "uft-id-delete" in cls_lower:
            action = "delete"
        elif "expand" in label_lower or "expand" in qtip_lower:
            action = "expand"
        elif "export" in label_lower or "excel" in label_lower or "uft-id-gridex" in cls_lower:
            action = "export"
        elif "add" in label_lower or "new" in label_lower or "uft-id-newrec" in cls_lower:
            action = "add"
        elif "run" in label_lower or "filter" in qtip_lower:
            action = "run_filter"

        button_entry = {
            "label": label,
            "class": cls,
            "tooltip": qtip,
            "href": href,
            "action": action,
            "sfn": sfn,
            "source_file": name,
        }
        button_map["buttons"].append(button_entry)

        if action != "unknown" or qtip:
            print(f"  Button: {label[:40]} (action={action}, qtip={qtip})")

print(f"\nTotal buttons: {len(button_map['buttons'])}")

with open(OUT_DIR / "button_action_map.json", "w") as f:
    json.dump(button_map, f, indent=2)
print("Wrote button_action_map.json")

print("\n" + "=" * 60)
print("Agents 2-7 analysis complete.")
print("=" * 60)
