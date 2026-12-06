#!/usr/bin/env python3
"""Agent 7 — Button & Action Scanner.

Scrapes all screens/*_frame.html files (local, read-only) with scrapling Selector
and produces button_action_map.json.

No browser automation, no CDP, no StealthyFetcher. Uses scrapling Selector only.
"""
import json
import os
import re
import glob
from scrapling import Selector

BASE = os.path.dirname(os.path.abspath(__file__))
SCREEN_DIR = os.path.join(BASE, "screens")
OUTPUT = os.path.join(BASE, "button_action_map.json")

ENVIRONMENT = "PRD"
TENANT = "QVMKX1703101517_PRD"

# uft-id -> likely action (fallback when label/tooltip give nothing)
# Friendly label for known uft-ids (used when the static HTML has no tooltip /
# inner text, e.g. icon-only global toolbar buttons).
LABEL_MAP = {
    "saverec": "Save Record",
    "newrec": "New Record",
    "deleterec": "Delete Record",
    "previousrec": "Previous Record",
    "nextrec": "Next Record",
    "copyrec": "Copy Record",
    "resetrec": "Reset Screen",
    "copylink": "Copy Link",
    "printrec": "Print Record",
    "printpreviewrec": "Print Preview",
    "help": "Help",
    "uploaddocument": "Create/Upload Document",
    "epak": "EPAK",
    "enterdesigner": "Screen Designer",
    "goforward": "Next Screen",
    "collapseleft": "Expand Left",
    "split": "Split View",
    "collapseright": "Expand Right",
    "tablist": "Tabs",
    "edit": "Edit",
    "runfilter": "Run Filter",
    "clearfilter": "Clear Filter",
    "gridexportexcel": "Export",
    "savegridlayout": "Save Grid Layout",
    "run": "Run",
    "clearrec": "Clear",
    "togglecollapse": "Toggle Collapse",
    "btnfilteroperator": "Filter Operator",
    "ok": "OK",
    "more": "More",
}

UFT_ACTION = {
    "saverec": "save",
    "newrec": "add",
    "deleterec": "delete",
    "edit": "edit",
    "runfilter": "filter",
    "clearfilter": "clear_filter",
    "gridexportexcel": "export",
    "savegridlayout": "save_grid_layout",
    "run": "run",
    "previousrec": "previous_record",
    "nextrec": "next_record",
    "copyrec": "copy_record",
    "resetrec": "reset",
    "copylink": "copy_link",
    "printrec": "print",
    "printpreviewrec": "print_preview",
    "help": "help",
    "uploaddocument": "upload_document",
    "epak": "epak",
    "enterdesigner": "screen_designer",
    "goforward": "next_screen",
    "collapseleft": "expand_left",
    "collapseright": "expand_right",
    "split": "split_view",
    "tablist": "tabs",
    "clearrec": "clear_record",
    "togglecollapse": "toggle_collapse",
    "ok": "ok",
    "more": "more",
    "btnfilteroperator": "filter_operator",
    "uploaddocument": "upload_document",
}

# uft-ids that belong to the global record toolbar (present on every tab)
GLOBAL_UFT = {
    "saverec", "newrec", "deleterec", "previousrec", "nextrec", "copyrec",
    "resetrec", "copylink", "printrec", "printpreviewrec", "help",
    "uploaddocument", "epak", "enterdesigner", "goforward", "collapseleft",
    "split", "collapseright", "tablist",
}

# uft-ids that are IPM/grid tab action buttons
IPM_UFT = {
    "edit", "saverec", "newrec", "deleterec", "runfilter", "clearfilter",
    "gridexportexcel",
}

TAB_UFT_PREFIX = "uft-id-tab-"


def screen_sfn_from_filename(filename):
    """Derive screen SFN from a frame filename.

    OSOBJA_0_frame.html -> OSOBJA
    OSOBJA_ipm_frame.html -> OSOBJA_ipm
    BSBHST_3_frame.html -> BSBHST
    """
    name = filename
    if name.endswith("_frame.html"):
        name = name[: -len("_frame.html")]
    name = re.sub(r"_\d+$", "", name)
    return name


def uft_code(uft_id):
    """Extract the action code from a uft-id like 'uft-id-edit' -> 'edit'."""
    if not uft_id:
        return ""
    return uft_id.split("-", 2)[-1] if "-" in uft_id else uft_id


def derive_label(inner_text, tooltip, uft_id):
    """Best-effort button label."""
    if inner_text and inner_text.strip():
        return inner_text.strip()
    if tooltip:
        # strip trailing shortcut like " (Ctrl+S)"
        label = re.sub(r"\s*\([^)]*\)\s*$", "", tooltip).strip()
        if label:
            return label
    if uft_id:
        code = uft_code(uft_id)
        if code in LABEL_MAP:
            return LABEL_MAP[code]
        return code
    return ""


def classify_toolbar(button_el, uft_id):
    """Classify a button into global | grid | record | top using its nearest
    ancestor .x-toolbar container, falling back to uft-id heuristics."""
    # walk up to find a toolbar ancestor
    el = button_el._root
    toolbar = None
    for _ in range(12):
        el = el.getparent()
        if el is None:
            break
        cls = el.get("class") or ""
        tokens = cls.split()
        if "x-toolbar" in tokens or "x-tab-bar" in tokens:
            toolbar = el
            break
    if toolbar is not None:
        tcls = toolbar.get("class") or ""
        tid = toolbar.get("id") or ""
        # count uft buttons inside this toolbar (lxml xpath on the element)
        btn_ufts = []
        for tb in toolbar.xpath('.//a[contains(@class,"uft-id-")]'):
            btn_ufts += [c for c in (tb.get("class") or "").split() if c.startswith("uft-id-")]
        if tid.startswith("maintoolbar"):
            return "global"
        if "grid-footer" in tcls or "dataspy" in tcls:
            return "grid"
        if "x-tab-bar" in tcls or (tid and "tab" in tid.lower()):
            return "top"
        # small record-level toolbar inside a grid (saverec/newrec/deleterec +
        # clearrec/togglecollapse) but not the main global toolbar
        rec = {"saverec", "newrec", "deleterec"}
        btn_codes = {uft_code(c) for c in btn_ufts}
        if rec.intersection(btn_codes) and len(btn_ufts) <= 8 and not tid.startswith("maintoolbar"):
            return "record"
        return "grid"
    # fallback: no toolbar ancestor
    if uft_id and uft_code(uft_id) in GLOBAL_UFT:
        return "global"
    return "grid"


def likely_action(uft_id, label, tooltip):
    if uft_id:
        code = uft_id.split("-", 2)[-1] if "-" in uft_id else uft_id
        # handle multi-part like gridexportexcel -> gridexportexcel
        if code in UFT_ACTION:
            return UFT_ACTION[code]
        # gridexportexcel
        if code == "gridexportexcel":
            return "export"
    text = (label + " " + (tooltip or "")).lower()
    for key, action in UFT_ACTION.items():
        if key in text:
            return action
    if "save" in text:
        return "save"
    if "delete" in text:
        return "delete"
    if "edit" in text:
        return "edit"
    if "export" in text or "excel" in text:
        return "export"
    if "filter" in text:
        return "filter"
    if "add" in text or "new" in text:
        return "add"
    if "print" in text:
        return "print"
    if "help" in text:
        return "help"
    if "copy" in text:
        return "copy"
    if "reset" in text:
        return "reset"
    return "other"


def scan_file(path):
    """Return list of button dicts for one frame file."""
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        html = fh.read()
    sel = Selector(content=html)
    seen = set()
    buttons = []

    candidates = sel.css(
        'button, a[role="button"], div[role="button"], div.x-btn, a[class*="uft-id-"]'
    )
    for b in candidates:
        root = b._root
        el_id = root.get("id")
        pos_key = (root.tag, el_id, root.get("class"))
        if pos_key in seen:
            continue
        seen.add(pos_key)

        attrib = root.attrib
        css_class = attrib.get("class", "") or ""
        uft_ids = [c for c in css_class.split() if c.startswith("uft-id-")]
        if not uft_ids:
            # only keep non-uft-id buttons if they have text or tooltip (real buttons)
            txt = " ".join(root.text_content().split())
            qtip = attrib.get("data-qtip")
            if not txt and not qtip:
                continue
        uft_id = uft_ids[0] if uft_ids else None
        if uft_id and uft_id.startswith(TAB_UFT_PREFIX):
            # tabs are navigation (Agent 6), not action buttons
            continue

        data_qtip = attrib.get("data-qtip")
        inner_els = b.css("span.x-btn-inner")
        inner_texts = [" ".join(x._root.text_content().split()) for x in inner_els]
        inner_text = inner_texts[0] if inner_texts else ""
        label = derive_label(inner_text, data_qtip, uft_id)
        tooltip = data_qtip if data_qtip else (label if label else None)

        action = likely_action(uft_id, label, tooltip)
        toolbar = classify_toolbar(b, uft_id)

        buttons.append({
            "label": label,
            "tooltip": tooltip,
            "data_qtip": data_qtip,
            "css_class": css_class,
            "uft_id": uft_id,
            "likely_action": action,
            "element_type": root.tag,
            "toolbar": toolbar,
        })
    return buttons


def main():
    files = sorted(glob.glob(os.path.join(SCREEN_DIR, "*_frame.html")))
    assert len(files) == 388, f"expected 388 frame files, found {len(files)}"

    buttons_by_screen = {}
    buttons_by_toolbar = {"global": [], "grid": [], "record": [], "top": []}
    total_raw = 0

    for path in files:
        sfn = screen_sfn_from_filename(os.path.basename(path))
        rel_html_file = "screens/" + os.path.basename(path)
        file_buttons = scan_file(path)
        total_raw += len(file_buttons)
        # dedupe within a screen by (uft_id, toolbar); keep the entry that has a
        # real tooltip (data-qtip) so icon-only buttons get friendly labels
        for btn in file_buttons:
            btn["screen_sfn"] = sfn
            btn["html_file"] = rel_html_file
            key = (btn["uft_id"], btn["toolbar"])
            existing = buttons_by_screen.setdefault(sfn, {})
            cur = existing.get(key)
            if cur is None:
                existing[key] = btn
                buttons_by_toolbar[btn["toolbar"]].append(btn)
            elif btn["data_qtip"] and not cur["data_qtip"]:
                # replace a qtip-less entry with one that has a tooltip
                existing[key] = btn
    # flatten the ordered dict (insertion order preserved)
    for sfn, d in buttons_by_screen.items():
        buttons_by_screen[sfn] = list(d.values())

    # total unique buttons across screens
    total_unique = sum(len(v) for v in buttons_by_screen.values())

    # IPM tab buttons (ppm) from the OSOBJA_ipm frame.
    # One entry per uft-id, preferring the grid/record toolbar action button
    # (e.g. "Add PM") over the global record button ("New Record").
    ipm_path = os.path.join(SCREEN_DIR, "OSOBJA_ipm_frame.html")
    IPM_ORDER = ["edit", "saverec", "newrec", "deleterec", "runfilter",
                 "clearfilter", "gridexportexcel"]
    ipm_buttons = []
    tab_code = "ppm"
    ipm_screen = "OSOBJA_ipm"
    if os.path.exists(ipm_path):
        by_code = {}
        for btn in scan_file(ipm_path):
            code = uft_code(btn["uft_id"])
            if code not in IPM_UFT:
                continue
            # rank: grid/record toolbar buttons first (the actual IPM tab actions)
            rank = 0 if btn["toolbar"] in ("grid", "record") else 1
            cur = by_code.get(code)
            if cur is None or (rank < cur[0]) or (rank == cur[0] and btn["data_qtip"] and not cur[1]["data_qtip"]):
                by_code[code] = (rank, btn)
        for code in IPM_ORDER:
            if code in by_code:
                b = by_code[code][1]
                ipm_buttons.append({
                    "label": b["label"],
                    "uft_id": b["uft_id"],
                    "likely_action": b["likely_action"],
                })

    # global toolbar buttons (unique, simplified), ordered as in the spec
    GLOBAL_ORDER = ["saverec", "newrec", "deleterec", "previousrec", "nextrec",
                    "copyrec", "resetrec", "copylink", "printrec",
                    "printpreviewrec", "help", "uploaddocument", "epak",
                    "enterdesigner", "goforward", "collapseleft", "split",
                    "collapseright", "tablist"]
    seen_global = set()
    global_list = []
    for code in GLOBAL_ORDER:
        for btn in buttons_by_toolbar["global"]:
            if btn["uft_id"] and uft_code(btn["uft_id"]) == code and code not in seen_global:
                seen_global.add(code)
                global_list.append({"label": btn["label"], "uft_id": btn["uft_id"]})
                break

    # simplify toolbar button records
    def simplify_list(lst):
        out = []
        seen = set()
        for b in lst:
            k = (b["uft_id"], b["label"], b["toolbar"])
            if k in seen:
                continue
            seen.add(k)
            out.append({
                "label": b["label"],
                "tooltip": b["tooltip"],
                "uft_id": b["uft_id"],
                "likely_action": b["likely_action"],
                "screen_sfn": b["screen_sfn"],
                "html_file": b["html_file"],
            })
        return out

    buttons_by_toolbar_simple = {
        k: simplify_list(v) for k, v in buttons_by_toolbar.items()
    }

    map_out = {
        "environment": ENVIRONMENT,
        "tenant": TENANT,
        "total_html_files_scanned": len(files),
        "total_buttons_found": total_raw,
        "total_buttons_unique": total_unique,
        "buttons_by_screen": {
            k: [
                {
                    "screen_sfn": k,
                    "label": b["label"],
                    "tooltip": b["tooltip"],
                    "data_qtip": b["data_qtip"],
                    "css_class": b["css_class"],
                    "uft_id": b["uft_id"],
                    "likely_action": b["likely_action"],
                    "element_type": b["element_type"],
                    "toolbar": b["toolbar"],
                    "html_file": b["html_file"],
                }
                for b in v
            ]
            for k, v in sorted(buttons_by_screen.items())
        },
        "buttons_by_toolbar": buttons_by_toolbar_simple,
        "ipm_tab_buttons": {
            "screen_sfn": ipm_screen,
            "tab_code": tab_code,
            "buttons": ipm_buttons,
        },
        "global_toolbar_buttons": global_list,
        "note": (
            "Button/action map for EAM (NCAMIS) PRD tenant QVMKX1703101517_PRD. "
            "Scraped with scrapling Selector from 388 local iframe HTML dumps "
            "(read-only; no CDP/browser). Dynamic ExtJS ids (button-1133) excluded; "
            "stable uft-id-* classes and data-qtip tooltips used. uft-id-tab-* "
            "tab navigation elements are handled by Agent 6 and excluded here. "
            "Toolbar classification via nearest ancestor .x-toolbar container "
            "(maintoolbar -> global; grid-footer/dataspy -> grid; small "
            "record toolbar -> record)."
        ),
    }

    with open(OUTPUT, "w", encoding="utf-8") as fh:
        json.dump(map_out, fh, indent=2, ensure_ascii=False)

    print(f"files scanned: {len(files)}")
    print(f"total buttons found (raw): {total_raw}")
    print(f"total unique buttons (per screen): {total_unique}")
    print(f"unique screens: {len(buttons_by_screen)}")
    print("buttons by toolbar:")
    for t, lst in buttons_by_toolbar_simple.items():
        print(f"  {t}: {len(lst)}")
    print(f"IPM tab buttons (ppm): {len(ipm_buttons)}")
    print(f"global toolbar buttons: {len(global_list)}")
    print(f"output: {OUTPUT}")


if __name__ == "__main__":
    main()
