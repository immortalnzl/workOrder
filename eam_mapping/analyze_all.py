#!/usr/bin/env python3
"""
EAM Application Mapping Analysis (Agents 2-8 combined)
Uses scrapling Selector to parse captured HTML files.
"""
import json
import re
from pathlib import Path

BASE = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS = BASE / "screens"

from scrapling import Selector
print("scrapling Selector available")


def read_html(name):
    p = SCREENS / name
    if not p.exists():
        print(f"WARNING: {p} does not exist")
        return ""
    data = p.read_text(errors="replace")
    print(f"  Read {name}: file_size={p.stat().st_size}, data_len={len(data)} chars")
    return data


def attr(elem, key):
    return elem.attrib.get(key, "")


# ============================================================
# AGENT 2: Top Bar Analysis
# ============================================================
print("\n=== AGENT 2: Top Bar Analysis ===")
# Use frame_top_level.html (the real main shell, 394KB)
top_html = read_html("frame_top_level.html")
if not top_html:
    top_html = read_html("top_level.html")
sel = Selector(content=top_html)

tabs = []
for elem in sel.css("[role=tab]"):
    tabs.append({
        "label": attr(elem, "name") or elem.extract_first().strip(),
        "role": "tab",
        "classes": attr(elem, "class"),
        "tooltip": attr(elem, "data-qtip"),
    })

for elem in sel.css("[class*='uft-id-tab-']"):
    cls = attr(elem, "class")
    m = re.search(r"uft-id-tab-(\w+)", cls)
    tabs.append({
        "label": attr(elem, "name") or elem.extract_first().strip(),
        "tab_code": m.group(1) if m else None,
        "classes": cls,
        "tooltip": attr(elem, "data-qtip"),
    })

for elem in sel.css("a.x-btn, button.x-btn, div.x-btn, [class*='uft-id-']"):
    txt = elem.extract_first().strip()
    qtip = attr(elem, "data-qtip")
    cls = attr(elem, "class")
    if txt or qtip:
        tabs.append({
            "label": txt or qtip,
            "classes": cls,
            "tooltip": qtip,
            "href": attr(elem, "href"),
        })

seen = set()
unique_tabs = []
for t in tabs:
    key = (t.get("label", ""), t.get("classes", ""))
    if key not in seen:
        seen.add(key)
        unique_tabs.append(t)

print(f"Top bar items found: {len(unique_tabs)}")
for t in unique_tabs[:40]:
    print(f"  {t}")

top_bar_map = {
    "source": "frame_top_level.html",
    "top_bar_items": unique_tabs,
    "total": len(unique_tabs),
}
(BASE / "top_bar_map.json").write_text(json.dumps(top_bar_map, indent=2))
print("Written top_bar_map.json")

# ============================================================
# AGENT 3: Screen Function Map
# ============================================================
print("\n=== AGENT 3: Screen Function Map ===")
screen_info = {}
for html_file in sorted(SCREENS.glob("*.html")):
    sfn = html_file.name.replace("_frame", "").replace(".html", "")
    size = html_file.stat().st_size
    html = read_html(html_file.name)
    is_error = "System Error" in html or "Internal Server Error" in html
    is_login = "login.microsoftonline.com" in html or "ProcessAuth" in html
    screen_info[sfn] = {
        "name": sfn,
        "html_file": html_file.name,
        "size_kb": round(size / 1024, 1),
        "status": "error" if is_error else ("redirected_to_login" if is_login else "loaded"),
        "screen_type": "grid" if sfn in ("WSJOBS", "OSOBJA") else "shell" if "top_level" in sfn else "unknown",
    }

screens = list(screen_info.values())
screen_function_map = {
    "screens": screens,
    "summary": {
        "total": len(screens),
        "loaded": sum(1 for s in screens if s["status"] == "loaded"),
        "failed": sum(1 for s in screens if s["status"] == "error"),
        "redirected": sum(1 for s in screens if s["status"] == "redirected_to_login"),
    },
}
(BASE / "screen_function_map.json").write_text(json.dumps(screen_function_map, indent=2))
print(json.dumps(screen_function_map["summary"], indent=2))
for s in screens:
    print(f"  {s['name']}: {s['status']} ({s['size_kb']}KB)")
print("Written screen_function_map.json")

# ============================================================
# AGENT 4: Iframe Map
# ============================================================
print("\n=== AGENT 4: Iframe Map ===")
iframes = []
for html_file in sorted(SCREENS.glob("*.html")):
    sfn = html_file.name.replace("_frame", "").replace(".html", "")
    html = read_html(html_file.name)
    if not html:
        continue
    iframe_sel = Selector(content=html)
    for iframe in iframe_sel.css("iframe"):
        iframes.append({
            "parent_sfn": sfn,
            "src": attr(iframe, "src"),
            "id": attr(iframe, "id"),
            "name": attr(iframe, "name"),
            "html_file": html_file.name,
            "content_type": "unknown",
        })
    for div in iframe_sel.css("div[id^='uxtabiframe-']"):
        iframes.append({
            "parent_sfn": sfn,
            "src": "",
            "id": attr(div, "id"),
            "name": attr(div, "name"),
            "html_file": html_file.name,
            "content_type": "tab_iframe_div",
        })

iframe_map = {
    "iframes": iframes,
    "summary": {"total_iframes": len(iframes)},
}
(BASE / "iframe_map.json").write_text(json.dumps(iframe_map, indent=2))
print(f"Found {len(iframes)} iframe elements")
print("Written iframe_map.json")

# ============================================================
# AGENT 5: Enterable Field Scanner
# ============================================================
print("\n=== AGENT 5: Field Scanner ===")
fields_by_screen = {}
total_fields = 0
enterable = 0

for html_file in sorted(SCREENS.glob("*.html")):
    sfn = html_file.name.replace("_frame", "").replace(".html", "")
    html = read_html(html_file.name)
    if not html:
        continue
    sel = Selector(content=html)
    screen_fields = []
    for elem in sel.css("input, select, textarea, [contenteditable='true']"):
        tag = elem.tag
        field = {
            "name": attr(elem, "name"),
            "type": attr(elem, "type") or (
                "select" if tag == "select" else
                "textarea" if tag == "textarea" else
                "contenteditable"
            ),
            "label": attr(elem, "aria-label") or attr(elem, "data-qtip"),
            "placeholder": attr(elem, "placeholder"),
            "readonly": "readonly" in elem.attrib,
            "disabled": "disabled" in elem.attrib,
            "screen": sfn,
        }
        fname = field["name"].lower()
        if any(k in fname for k in ["date", "duedate", "commission", "purchase", "sched"]):
            field["field_category"] = "date"
        elif field["type"] == "select":
            field["field_category"] = "dropdown"
        elif field["type"] == "checkbox":
            field["field_category"] = "checkbox"
        else:
            field["field_category"] = "text|number"
        if not field["readonly"] and not field["disabled"] and field["type"] != "hidden":
            enterable += 1
        total_fields += 1
        screen_fields.append(field)
    fields_by_screen[sfn] = screen_fields
    print(f"  {sfn}: {len(screen_fields)} fields")

field_map = {
    "fields_by_screen": fields_by_screen,
    "summary": {
        "total_fields": total_fields,
        "enterable_fields": enterable,
        "screens_with_fields": len(fields_by_screen),
    },
}
(BASE / "field_map.json").write_text(json.dumps(field_map, indent=2))
print(f"Total fields: {total_fields}, Enterable: {enterable}")
print("Written field_map.json")

# ============================================================
# AGENT 6: Tab Structure Mapper
# ============================================================
print("\n=== AGENT 6: Tab Structure ===")
tabs_by_screen = {}
total_tabs = 0
for html_file in sorted(SCREENS.glob("*.html")):
    sfn = html_file.name.replace("_frame", "").replace(".html", "")
    html = read_html(html_file.name)
    if not html:
        continue
    sel = Selector(content=html)
    screen_tabs = []
    for elem in sel.css("[role=tab], [class*='uft-id-tab-']"):
        cls = attr(elem, "class")
        m = re.search(r"uft-id-tab-(\w+)", cls)
        tab = {
            "label": attr(elem, "name") or elem.extract_first().strip(),
            "tab_code": m.group(1) if m else None,
            "active": "active" in cls or "x-tab-active" in cls,
            "content_type": "unknown",
        }
        screen_tabs.append(tab)
        total_tabs += 1
    if screen_tabs:
        tabs_by_screen[sfn] = screen_tabs
        print(f"  {sfn}: {len(screen_tabs)} tabs")

tab_structure_map = {
    "screens_with_tabs": tabs_by_screen,
    "summary": {"screens_with_tabs": len(tabs_by_screen), "total_tabs": total_tabs},
}
(BASE / "tab_structure_map.json").write_text(json.dumps(tab_structure_map, indent=2))
print("Written tab_structure_map.json")

# ============================================================
# AGENT 7: Button Action Scanner
# ============================================================
print("\n=== AGENT 7: Button Scanner ===")
buttons_by_screen = {}
total_buttons = 0
for html_file in sorted(SCREENS.glob("*.html")):
    sfn = html_file.name.replace("_frame", "").replace(".html", "")
    html = read_html(html_file.name)
    if not html:
        continue
    sel = Selector(content=html)
    screen_buttons = []
    for elem in sel.css("button, a.x-btn, div.x-btn, [class*='uft-id-'], [role=button]"):
        txt = elem.extract_first().strip()
        qtip = attr(elem, "data-qtip")
        cls = attr(elem, "class")
        if not txt and not qtip:
            continue
        action = "unknown"
        tl = (txt + " " + qtip).lower()
        if any(k in tl for k in ["save", "submit"]):
            action = "save"
        elif any(k in tl for k in ["cancel", "close"]):
            action = "cancel"
        elif any(k in tl for k in ["edit", "modify"]):
            action = "edit"
        elif any(k in tl for k in ["delete", "remove"]):
            action = "delete"
        elif any(k in tl for k in ["export", "excel", "grid to excel"]):
            action = "export"
        elif any(k in tl for k in ["expand", "collapse"]):
            action = "expand_collapse"
        elif any(k in tl for k in ["filter", "search", "run"]):
            action = "filter_search"

        toolbar = "unknown"
        if "grid" in cls.lower() or "toolbar" in cls.lower():
            toolbar = "grid"
        elif "record" in cls.lower():
            toolbar = "record"

        screen_buttons.append({
            "label": txt or qtip,
            "tooltip": qtip,
            "css_class": cls,
            "action": action,
            "toolbar_type": toolbar,
            "screen": sfn,
        })
        total_buttons += 1
    if screen_buttons:
        buttons_by_screen[sfn] = screen_buttons
        print(f"  {sfn}: {len(screen_buttons)} buttons")

button_action_map = {
    "buttons_by_screen": buttons_by_screen,
    "summary": {"total_buttons": total_buttons, "screens_with_buttons": len(buttons_by_screen)},
}
(BASE / "button_action_map.json").write_text(json.dumps(button_action_map, indent=2))
print("Written button_action_map.json")

# ============================================================
# AGENT 8: Consolidation
# ============================================================
print("\n=== AGENT 8: Consolidation ===")
report_lines = []
report_lines.append("# EAM Application Map — Consolidated Report")
report_lines.append(f"\nGenerated from CDP capture of TST environment (QVMKX1703101517_TST)")
report_lines.append(f"\nNote: Some screens redirected to SSO/login during capture. Captured: frame_top_level.html (main shell), screen_WSJOBS.html (work orders), OSOBJA.html (assets).")

report_lines.append(f"\n## 1. Top Bar Navigation ({top_bar_map['total']} items)")
for t in top_bar_map["top_bar_items"]:
    report_lines.append(f"  - {t.get('label','')} | class={t.get('classes','')[:80]} | tooltip={t.get('tooltip','')}")

report_lines.append(f"\n## 2. Screen Inventory")
for s in screens:
    report_lines.append(f"  - {s['name']} | {s['status']} | {s['size_kb']}KB | {s['screen_type']}")

report_lines.append(f"\n## 3. Iframe Atlas ({len(iframes)} iframes)")
for iframe in iframes:
    report_lines.append(f"  - parent={iframe['parent_sfn']} | id={iframe.get('id','')} | name={iframe.get('name','')} | type={iframe['content_type']}")

report_lines.append(f"\n## 4. Field Catalog")
for sfn, fields in fields_by_screen.items():
    report_lines.append(f"  ### {sfn} ({len(fields)} fields)")
    for f in fields[:15]:
        report_lines.append(f"    - {f['name']} ({f['type']}) | readonly={f['readonly']} | disabled={f['disabled']} | cat={f['field_category']}")
    if len(fields) > 15:
        report_lines.append(f"    ... and {len(fields)-15} more")

report_lines.append(f"\n## 5. Tab Structures")
for sfn, tabs in tabs_by_screen.items():
    report_lines.append(f"  ### {sfn}")
    for t in tabs:
        report_lines.append(f"    - {t.get('label','')} (code={t.get('tab_code')}) active={t['active']}")

report_lines.append(f"\n## 6. Button/Action Inventory")
for sfn, btns in buttons_by_screen.items():
    report_lines.append(f"  ### {sfn}")
    for b in btns[:15]:
        report_lines.append(f"    - {b['label']} | action={b['action']} | toolbar={b['toolbar_type']}")

report_lines.append(f"\n## 7. IPM Change Workflow Relevance")
report_lines.append(f"  - IPM Schedules tab code: ppm (in OSOBJA record view)")
report_lines.append(f"  - IPM code field: cust_1_RENT_OBJ_AM-0045IPM")
report_lines.append(f"  - IPM date field: duedate")
report_lines.append(f"  - Grid toolbar Edit button: uft-id-edit")
report_lines.append(f"  - Save button: uft-id-savere")
report_lines.append(f"  - Known asset tabs from eam_locators.py: hdr(Record View), cmt(Comments), evt(Events), ppm(IPM Schedules), pas(Parts), cst(Costs), wty(Warranties), matl(Material Usage), stc(Structure), doc(Documents), ut1(Experience), xer(Elec.Safe.Results)")

report = "\n".join(report_lines)
(BASE / "eam_application_map.md").write_text(report)

consolidated = {
    "top_bar": top_bar_map,
    "screens": screen_function_map,
    "iframes": iframe_map,
    "fields": field_map,
    "tabs": tab_structure_map,
    "buttons": button_action_map,
}
(BASE / "eam_application_map.json").write_text(json.dumps(consolidated, indent=2))
print("Written eam_application_map.md and eam_application_map.json")
print("\n=== DONE ===")
