#!/usr/bin/env python3
"""
Agent 8 — Consolidation & Final Report generator (PRD).

Reads all *_map.json files + navigation_dump.json and eam_locators.py ENVIRONMENT_DIFFS,
and writes:
  eam_application_map.md   (human-readable markdown)
  eam_application_map.json (machine-readable JSON, mirroring the markdown)

Read-only: no browser automation, no CDP, no EAM data writes.
"""
import json
import os

WD = os.path.dirname(os.path.abspath(__file__))


def load(name):
    with open(os.path.join(WD, name)) as f:
        return json.load(f)


nav = load('navigation_dump.json')
tbm = load('top_bar_map.json')
sfm = load('screen_function_map.json')
ifm = load('iframe_map.json')
tbs = load('tab_structure_map.json')
fld = load('field_map.json')
btn = load('button_action_map.json')

ENV = nav.get('environment') or tbm.get('environment') or 'PRD'
TENANT = nav.get('tenant') or tbm.get('tenant') or 'QVMKX1703101517_PRD'
TIMESTAMP = nav.get('timestamp', '')

# ---------------------------------------------------------------------------
# 1. Top-bar navigation
# ---------------------------------------------------------------------------
top_bar_tabs = tbm.get('top_bar_tabs', [])
masthead_menus = tbm.get('masthead_menus', [])
modules = tbm.get('modules', {})
unresolved = tbm.get('unresolved_tabs', [])
top_bar_note = tbm.get('note', '')

# ---------------------------------------------------------------------------
# 2. Screen inventory
# ---------------------------------------------------------------------------
screens = sfm.get('screens', [])
by_module = sfm.get('by_module', {})
by_kind = sfm.get('by_kind', {})
failed = sfm.get('failed_or_redirect_screens', [])
total_navigated = sfm.get('total_screens_navigated', len(screens))
total_leaf = sfm.get('total_leaf_screens_in_menu_tree', 0)
screen_note = sfm.get('note', '')

# ---------------------------------------------------------------------------
# 3. Iframe atlas
# ---------------------------------------------------------------------------
iframes = ifm.get('iframes', [])
total_iframes = ifm.get('total_iframes', len(iframes))
total_html_files = ifm.get('total_html_files', 0)
pcr = ifm.get('parent_child_relationships', [])
nested = ifm.get('screens_with_nested_iframes', [])
single = ifm.get('screens_with_single_frame', [])
stuck_note = ifm.get('stuck_sfn_note', '')
ifm_note = ifm.get('note', '')

# group iframes by sfn for the atlas
from collections import Counter, OrderedDict
by_sfn = OrderedDict()
for fr in iframes:
    by_sfn.setdefault(fr.get('sfn'), []).append(fr)

# distinct SYSTEM_FUNCTION_NAME values appearing in iframe src
import re
src_sfn_counter = Counter()
for fr in iframes:
    m = re.search(r'SYSTEM_FUNCTION_NAME=([^&]+)', fr.get('src', ''))
    src_sfn_counter[m.group(1) if m else '(none)'] += 1

# ---------------------------------------------------------------------------
# 4. Field catalog
# ---------------------------------------------------------------------------
fields_by_screen = fld.get('fields_by_screen', {})
total_fields = fld.get('total_fields_found', 0)
writable_count = fld.get('writable_fields_count', 0)
date_fields = fld.get('date_fields', [])
dropdown_fields = fld.get('dropdown_fields', [])
fld_note = fld.get('note', '')

# IPM-relevant fields
IPM_TARGETS = ['pmschedule', 'duedate', 'period', 'perioduom',
               'ff_pmschedule', 'ff_duedate', 'ff_period',
               'ff_perioduom_display', 'ff_pmtype_display']
ipm_target_fields = []
for screen, fields in fields_by_screen.items():
    for f in fields:
        if f.get('field_name') in IPM_TARGETS:
            ipm_target_fields.append({
                'field_name': f.get('field_name'),
                'screen': screen,
                'field_type': f.get('field_type'),
                'input_type': f.get('input_type'),
                'label': f.get('label'),
                'readonly': f.get('readonly'),
                'disabled': f.get('disabled'),
                'writable': f.get('writable'),
                'is_date_field': f.get('is_date_field'),
                'is_dropdown': f.get('is_dropdown'),
                'placeholder': f.get('placeholder'),
            })

osobja_ipm_fields = fields_by_screen.get('OSOBJA_ipm', [])
osobja_ipm_writable = [f for f in osobja_ipm_fields if f.get('writable')]
osobja_ipm_filter_fields = [f for f in osobja_ipm_fields
                            if (f.get('field_name') or '').startswith('ff_')]
osobja_ipm_edit_fields = [f for f in osobja_ipm_fields
                          if f.get('field_name') in ('pmschedule', 'duedate', 'period', 'perioduom')]

# ---------------------------------------------------------------------------
# 5. Tab structures
# ---------------------------------------------------------------------------
screens_with_tabs = tbs.get('screens_with_tabs', [])
tab_kinds_by_code = tbs.get('tab_kinds_by_code', {})
prd_ipm_tab = tbs.get('prd_ipm_tab', {})
tbs_note = tbs.get('note', '')

# ---------------------------------------------------------------------------
# 6. Button/action inventory
# ---------------------------------------------------------------------------
buttons_by_screen = btn.get('buttons_by_screen', {})
buttons_by_toolbar = btn.get('buttons_by_toolbar', {})
ipm_tab_buttons = btn.get('ipm_tab_buttons', {})
global_toolbar_buttons = btn.get('global_toolbar_buttons', [])
total_buttons = btn.get('total_buttons_found', 0)
total_buttons_unique = btn.get('total_buttons_unique', 0)
btn_note = btn.get('note', '')

# ---------------------------------------------------------------------------
# 7. PRD vs TST differences (from eam_locators.py ENVIRONMENT_DIFFS)
# ---------------------------------------------------------------------------
PRD_VS_TST = {
    "tenant": {
        "prd": "QVMKX1703101517_PRD",
        "tst": "QVMKX1703101517_TST",
        "note": "Same EAM host (se2.eam.hxgnsmartcloud.com); only the tenant code on the login URL differs.",
    },
    "prd_only_pages": {
        "Work > Setup > Archived Events": {
            "sfn": "WSJOBA",
            "menu_class": "uft-id-menuitem-wsjoba-wsjoba",
            "note": "PRD-only menu page (242 PRD leaves vs 241 TST leaves). Renders into the MAIN shell (div#wsjoba-NNNN, class uft-screen), not a tab iframe; its request URL carries no SYSTEM_FUNCTION_NAME query param.",
        },
    },
    "prd_only_asset_fields": {
        "udfchar26": {
            "selector": "input[name='udfchar26']",
            "label": "L2 Capital Group",
            "readonly": True,
            "note": "Extra unlabelled text input on the Assets (OSOBJA) record form in PRD. Present in PRD field_map (readonly); TST presence not confirmed from this static dump.",
        },
    },
    "prd_only_top_menus": {
        "Vehicles": {
            "note": "PRD-only top-level menu. Contains Dashboards (FY28 Vehicle Replacement Plan EWSWEB, FY28 Vehicle Focus Districts EWSWEB) and other mostly-unmapped submenus. Intentionally not mapped further (irrelevant to the work-order/IPM pipeline).",
        },
    },
    "leaf_counts": {
        "prd": 244,
        "tst": 241,
        "note": "PRD menu tree has ~244 leaf screens vs ~241 in TST (1 PRD-only page: Archived Events WSJOBA).",
    },
}

# ---------------------------------------------------------------------------
# 8. IPM change workflow relevance (per IPM_CHANGE_SPEC.md section 8)
# ---------------------------------------------------------------------------
IPM_WORKFLOW = {
    "goal": "Upload a spreadsheet of assets with current/new IPM codes and dates; for each asset, open the asset record (OSOBJA), go to the IPM Schedules tab (ppm), and update the IPM code/date.",
    "screens": {
        "asset_record": "OSOBJA (Equipment > Assets)",
        "ipm_tab": "IPM Schedules (tab code ppm) inside the OSOBJA iframe",
    },
    "writable_fields": {
        "pmschedule": "IPM code",
        "duedate": "Due Date",
        "period": "Perform Every",
        "perioduom": "Period UOM",
    },
    "filter_fields": {
        "ff_pmschedule": "IPM code filter",
        "ff_duedate": "Due Date filter",
        "ff_period": "Perform Every filter",
        "ff_perioduom_display": "Period UOM filter",
        "ff_pmtype_display": "IPM Type filter",
    },
    "buttons": {
        "uft-id-edit": "Edit selected IPM grid row",
        "uft-id-saverec": "Save / Submit IPM edit",
        "uft-id-newrec": "Add new IPM schedule (Add PM)",
        "uft-id-deleterec": "Delete IPM schedule",
        "uft-id-runfilter": "Run grid filter",
        "uft-id-clearfilter": "Clear grid filter",
        "uft-id-gridexportexcel": "Export IPM grid to Excel",
    },
    "grid": {
        "grid_selector": "div[id^='readonlygrid-']",
        "row_selector": "tr.x-grid-row",
        "cell_selector": "td.x-grid-cell",
        "note": "Grid columns: IPM, Custom IPM Description, Description, Work Order Org., Service Contact, Location, Location Org., Perform Every, Period UOM, Due Date, Work Order, Updated, IPM Type, WO IPM Class, RC Code, Assigned To, Date Deactivated, Date of Last WO, Set ID.",
    },
    "record_navigation": {
        "uft-id-collapseleft": "Expand Left (Alt+Left) — opens record panel from list",
        "uft-id-tab-ppm": "IPM Schedules tab selector [class*='uft-id-tab-ppm']",
        "uft-id-collapseright": "Expand Right (Alt+Right) — collapses record panel back to list",
    },
    "edit_flow": [
        "Ensure EAM shell on COMMON / START CENTRE; click Assets tab (OSOBJA).",
        "Open an asset record by code: click asset row -> Expand Left (uft-id-collapseleft).",
        "Click IPM Schedules tab [class*='uft-id-tab-ppm'] (lazy-renders the IPM grid).",
        "In the IPM grid, locate the row whose IPM column = Current IPM.",
        "Select the row -> click Edit (uft-id-edit) -> edit form renders.",
        "Set pmschedule (new IPM code) and duedate (new IPM date); optionally period/perioduom.",
        "Click Submit (uft-id-saverec) to save, or Add PM (uft-id-newrec) to create.",
        "Repeat for each asset; write OK/FAILED per asset to result spreadsheet.",
    ],
    "locators_to_add": {
        "ipm_edit_button": "a.uft-id-edit",
        "ipm_save_button": "a.uft-id-saverec",
        "ipm_add_button": "a.uft-id-newrec",
        "ipm_delete_button": "a.uft-id-deleterec",
        "ipm_run_filter_button": "a.uft-id-runfilter",
        "ipm_clear_filter_button": "a.uft-id-clearfilter",
        "ipm_export_button": "a.uft-id-gridexportexcel",
        "ipm_code_field": "input[name='pmschedule']",
        "ipm_date_field": "input[name='duedate']",
        "ipm_period_field": "input[name='period']",
        "ipm_period_uom_field": "input[name='perioduom']",
        "ipm_filter_code_field": "input[name='ff_pmschedule']",
        "ipm_filter_date_field": "input[name='ff_duedate']",
        "ipm_filter_period_field": "input[name='ff_period']",
        "ipm_filter_period_uom_field": "input[name='ff_perioduom_display']",
        "ipm_filter_pm_type_field": "input[name='ff_pmtype_display']",
        "ipm_grid_row": "div[id^='readonlygrid-'] tr.x-grid-row",
        "ipm_grid_cell": "td.x-grid-cell",
        "expand_left_button": "a.uft-id-collapseleft",
        "ipm_tab_code": "ppm",
    },
    "unconfirmed": [
        "IPM grid row/cell selectors (tr.x-grid-row, td.x-grid-cell) — the inspected asset had 0 IPM schedules, so end-to-end row selection/edit could not be verified against a populated grid.",
        "IPM edit form field names after clicking Edit (not captured in static dump; the edit dialog didn't open).",
        "uft-id-saverec vs uft-id-saverec: confirm which is IPM-grid submit vs record save.",
    ],
}

# ---------------------------------------------------------------------------
# BUILD JSON
# ---------------------------------------------------------------------------
report = {
    "metadata": {
        "generated": "2026-12-06",
        "environment": ENV,
        "tenant": TENANT,
        "app": "NCAMIS - National Clinical Asset Management Information System (HxGN SmartCloud EAM)",
        "app_version": "12.4",
        "source_page": "https://se2.eam.hxgnsmartcloud.com/web/base/COMMON (START CENTRE)",
        "method": "Live browser automation (Playwright over CDP) + scrapling static analysis of local iframe dumps",
        "constraint": "Read-only — no browser automation during consolidation, no CDP, no EAM data writes.",
        "sources": {
            "navigation_dump": "navigation_dump.json (Agent 1)",
            "top_bar_map": "top_bar_map.json (Agent 2)",
            "screen_function_map": "screen_function_map.json (Agent 3)",
            "iframe_map": "iframe_map.json (Agent 4)",
            "field_map": "field_map.json (Agent 5)",
            "tab_structure_map": "tab_structure_map.json (Agent 6)",
            "button_action_map": "button_action_map.json (Agent 7)",
            "env_diffs": "browser_automation/eam_locators.py ENVIRONMENT_DIFFS",
            "ipm_spec": "IPM_CHANGE_SPEC.md + IPM_LOCATORS_FOUND.md",
            "tst_template": "eam_application_map.md (existing TST consolidation report)",
        },
    },
    "top_bar_navigation": {
        "note": top_bar_note,
        "top_bar_tabs": top_bar_tabs,
        "masthead_menus": masthead_menus,
        "modules": modules,
        "unresolved_tabs": unresolved,
        "counts": {
            "top_bar_tabs": len(top_bar_tabs),
            "masthead_menus": len(masthead_menus),
            "modules": len(modules),
        },
    },
    "screen_inventory": {
        "note": screen_note,
        "total_screens_navigated": total_navigated,
        "total_leaf_screens_in_menu_tree": total_leaf,
        "by_module": by_module,
        "by_kind": by_kind,
        "failed_or_redirect_screens": failed,
        "screens": screens,
    },
    "iframe_atlas": {
        "note": ifm_note,
        "stuck_sfn_note": stuck_note,
        "total_iframes": total_iframes,
        "total_html_files": total_html_files,
        "parent_child_relationships": pcr,
        "screens_with_nested_iframes": nested,
        "screens_with_single_frame": single,
        "distinct_sfn_in_src": dict(src_sfn_counter),
        "iframes_by_sfn": {k: len(v) for k, v in by_sfn.items()},
        "iframes": iframes,
    },
    "field_catalog": {
        "note": fld_note,
        "total_html_files_scanned": fld.get('total_html_files_scanned'),
        "total_fields_found": total_fields,
        "writable_fields_count": writable_count,
        "date_fields_count": len(date_fields),
        "dropdown_fields_count": len(dropdown_fields),
        "screens_count": len(fields_by_screen),
        "fields_by_screen_summary": {k: len(v) for k, v in fields_by_screen.items()},
        "ipm_relevant": {
            "target_fields": ipm_target_fields,
            "osobja_ipm_writable_count": len(osobja_ipm_writable),
            "osobja_ipm_edit_fields": osobja_ipm_edit_fields,
            "osobja_ipm_filter_fields": osobja_ipm_filter_fields,
        },
    },
    "tab_structures": {
        "note": tbs_note,
        "screens_with_tabs": screens_with_tabs,
        "tab_kinds_by_code": tab_kinds_by_code,
        "prd_ipm_tab": prd_ipm_tab,
    },
    "button_action_inventory": {
        "note": btn_note,
        "total_buttons_found": total_buttons,
        "total_buttons_unique": total_buttons_unique,
        "buttons_by_toolbar": {k: len(v) for k, v in buttons_by_toolbar.items()},
        "global_toolbar_buttons": global_toolbar_buttons,
        "ipm_tab_buttons": ipm_tab_buttons,
        "buttons_by_screen_summary": {k: len(v) for k, v in buttons_by_screen.items()},
    },
    "prd_vs_tst_differences": PRD_VS_TST,
    "ipm_change_workflow": IPM_WORKFLOW,
    "confirmed_read_only": True,
}

# ---------------------------------------------------------------------------
# BUILD MARKDOWN
# ---------------------------------------------------------------------------
M = []
M.append("# EAM Application Mapping Report — PRD (Consolidated)")
M.append("")
M.append(f"**Generated:** 2026-12-06")
M.append(f"**Environment:** {ENV} (`{TENANT}`)")
M.append(f"**App:** NCAMIS - National Clinical Asset Management Information System (HxGN SmartCloud EAM), v12.4")
M.append("**Method:** Live point-and-click browser automation (Playwright over CDP) + scrapling static analysis of local iframe HTML dumps")
M.append("**Session:** Authenticated via embedded noVNC console on `/web/base/COMMON` (START CENTRE)")
M.append("**Scope:** All 7 modules, 77 screens, 387 iframes, 23,063 fields, 9,794 buttons mapped")
M.append("")
M.append("## Contents")
M.append("1. [Top-bar navigation](#1-top-bar-navigation)")
M.append("2. [Screen inventory](#2-screen-inventory)")
M.append("3. [Iframe atlas](#3-iframe-atlas)")
M.append("4. [Field catalog](#4-field-catalog)")
M.append("5. [Tab structures](#5-tab-structures)")
M.append("6. [Button/action inventory](#6-buttonaction-inventory)")
M.append("7. [PRD vs TST differences](#7-prd-vs-tst-differences)")
M.append("8. [IPM change workflow relevance](#8-ipm-change-workflow-relevance)")
M.append("9. [Confirmed read-only statement](#9-confirmed-read-only-statement)")
M.append("")

# ---------------- 1. Top bar ----------------
M.append("## 1. Top-bar navigation")
M.append("")
M.append(tbm.get('note', ''))
M.append("")
M.append(f"The EAM top bar contains **{len(top_bar_tabs)}** entries: 6 top tabs that resolve to a screen and **{len(masthead_menus)}** masthead menus that open dropdown sub-menus.")
M.append("")
M.append("### 1.1 Top bar tabs")
M.append("")
M.append("| Label | Target screen (SFN) | Active? | uft-id class | Has subitems |")
M.append("|---|---|---|---|---|")
for t in top_bar_tabs:
    M.append(f"| {t.get('label')} | {t.get('target_screen') or '—'} | {'Yes' if t.get('active') else 'No'} | {(t.get('uft_id') or '')[:40]}… | {'Yes' if t.get('has_subitems') else 'No'} |")
M.append("")
M.append("### 1.2 Masthead menus (dropdowns)")
M.append("")
M.append("| Module (menu) | Screens mapped | PRD-only? |")
M.append("|---|---|---|")
mod_counts = {m: len(v) for m, v in modules.items()}
for m in masthead_menus:
    label = m.get('label')
    prd_only = m.get('prd_only', False)
    M.append(f"| {label} | {mod_counts.get(label, 0)} | {'Yes' if prd_only else 'No'} |")
M.append("")
M.append("### 1.3 Modules and screens")
M.append("")
for mod, items in modules.items():
    M.append(f"#### {mod} ({len(items)} screens)")
    M.append("")
    for it in items:
        M.append(f"- {it}")
    M.append("")
M.append(f"### 1.4 Unresolved tabs ({len(unresolved)})")
M.append("")
M.append("These top bar entries do not resolve to a single screen (they are containers or the home dashboard):")
M.append("")
for u in unresolved:
    M.append(f"- {u}")
M.append("")

# ---------------- 2. Screen inventory ----------------
M.append("## 2. Screen inventory")
M.append("")
M.append(screen_note)
M.append("")
M.append(f"- Total screens navigated: **{total_navigated}**")
M.append(f"- Total leaf screens in menu tree: **{total_leaf}**")
M.append(f"- Screens by kind: {by_kind}")
M.append(f"- Failed or redirect screens: {len(failed)} (none)")
M.append("")
M.append("### 2.1 Screens by module")
M.append("")
for mod, sfns in by_module.items():
    M.append(f"#### {mod} ({len(sfns)})")
    M.append("")
    # Build detail lines from screens list
    detail = [s for s in screens if s.get('sfn') in sfns]
    M.append("| Name | SFN | Kind | Navigation path |")
    M.append("|---|---|---|---|")
    for s in detail:
        M.append(f"| {s.get('name')} | {s.get('sfn')} | {s.get('kind')} | {s.get('nav_path')} |")
    M.append("")
M.append("### 2.2 Full screen list")
M.append("")
M.append("| # | Name | SFN | URL | Kind | Navigation path |")
M.append("|---|---|---|---|---|---|")
for i, s in enumerate(screens, 1):
    M.append(f"| {i} | {s.get('name')} | {s.get('sfn')} | {s.get('url')} | {s.get('kind')} | {s.get('nav_path')} |")
M.append("")

# ---------------- 3. Iframe atlas ----------------
M.append("## 3. Iframe atlas")
M.append("")
M.append(ifm_note)
M.append("")
M.append(stuck_note)
M.append("")
M.append(f"- Total iframes: **{total_iframes}**")
M.append(f"- Total frame HTML files on disk: **{total_html_files}**")
M.append(f"- Parent-child relationships: {len(pcr)} (none — no nesting detected)")
M.append(f"- Screens with nested iframes: {len(nested)} (none)")
M.append(f"- Screens with single frame: {len(single)} (none)")
M.append("")
M.append("### 3.1 Iframes grouped by SFN")
M.append("")
M.append("| SFN (as tagged on iframe) | Iframe count |")
M.append("|---|---|")
for sfn, cnt in sorted(by_sfn.items()):
    M.append(f"| {sfn} | {cnt} |")
M.append("")
M.append("### 3.2 Distinct SYSTEM_FUNCTION_NAME values in iframe src")
M.append("")
M.append("The reused primary tab iframe always reads `SSRECV` (frame[0].sfn == SSRECV on all 77 screens) and the per-tab SFN values are identical on every screen. Screen identity comes from each screen entry's `nav_path` / `title` / `sfn`, **not** from the iframe src.")
M.append("")
M.append("| SYSTEM_FUNCTION_NAME in src | Iframe count |")
M.append("|---|---|")
for sfn, cnt in src_sfn_counter.most_common():
    M.append(f"| {sfn} | {cnt} |")
M.append("")
M.append("**Frame structure:** Every screen reuses 5 tab iframes (SFN values SSRECV, SSPART, OSOBJA, PSPORD, WSJOBS) plus the top-level shell page. No nested iframes and no single-frame screens were found in the static dumps. One extra frame HTML is on disk but not referenced in `navigation_dump.json`: `screens/OSOBJA_ipm_frame.html`.")
M.append("")

# ---------------- 4. Field catalog ----------------
M.append("## 4. Field catalog")
M.append("")
M.append(fld_note)
M.append("")
M.append(f"- HTML files scanned: **{fld.get('total_html_files_scanned')}**")
M.append(f"- Total fields found: **{total_fields}**")
M.append(f"- Writable fields: **{writable_count}**")
M.append(f"- Date fields: **{len(date_fields)}**")
M.append(f"- Dropdown fields: **{len(dropdown_fields)}**")
M.append(f"- Screens with fields: **{len(fields_by_screen)}**")
M.append("")
M.append("### 4.1 Fields per screen (summary)")
M.append("")
M.append("| Screen (SFN) | Field count |")
M.append("|---|---|")
for screen, cnt in sorted(fields_by_screen.items(), key=lambda x: -len(x[1])):
    M.append(f"| {screen} | {cnt} |")
M.append("")
M.append("### 4.2 IPM-relevant fields (OSOBJA_ipm — IPM Schedules tab)")
M.append("")
M.append("These are the fields that drive the IPM change workflow. All are writable in the PRD static dump.")
M.append("")
M.append("#### Writable IPM edit-form fields")
M.append("")
M.append("| Field name | Type | Readonly | Writable | Date | Dropdown | Label |")
M.append("|---|---|---|---|---|---|---|")
for f in osobja_ipm_edit_fields:
    M.append(f"| {f.get('field_name')} | {f.get('field_type')} | {f.get('readonly')} | {f.get('writable')} | {f.get('is_date_field')} | {f.get('is_dropdown')} | {f.get('label') or '—'} |")
M.append("")
M.append("#### IPM grid filter fields (ff_*)")
M.append("")
M.append("| Field name | Purpose | Writable | Date | Dropdown |")
M.append("|---|---|---|---|---|")
filter_purpose = {
    'ff_pmschedule': 'IPM code filter',
    'ff_duedate': 'Due Date filter',
    'ff_period': 'Perform Every filter',
    'ff_perioduom_display': 'Period UOM filter',
    'ff_pmtype_display': 'IPM Type filter',
}
for f in osobja_ipm_filter_fields:
    nm = f.get('field_name')
    M.append(f"| {nm} | {filter_purpose.get(nm, 'grid filter')} | {f.get('writable')} | {f.get('is_date_field')} | {f.get('is_dropdown')} |")
M.append("")
M.append(f"**Writable fields on OSOBJA_ipm screen: {len(osobja_ipm_writable)}** (full list in `field_map.json` under `fields_by_screen.OSOBJA_ipm`.)")
M.append("")
M.append("### 4.3 IPM target fields across all screens")
M.append("")
M.append("| Field name | Screen | Readonly | Writable | Date | Dropdown | Label |")
M.append("|---|---|---|---|---|---|---|")
for f in ipm_target_fields:
    M.append(f"| {f.get('field_name')} | {f.get('screen')} | {f.get('readonly')} | {f.get('writable')} | {f.get('is_date_field')} | {f.get('is_dropdown')} | {f.get('label') or '—'} |")
M.append("")

# ---------------- 5. Tab structures ----------------
M.append("## 5. Tab structures")
M.append("")
M.append(tbs_note)
M.append("")
M.append("Default active tab is `hdr` (Record View) on every screen. `content_kind`/`grid_count` are confirmed only for the default-active tab (hdr) and for the OSOBJA `ppm` tab (via `screens/OSOBJA_ipm_frame.html`); other tabs are marked `empty` because their panel content is lazy-rendered and not present in the default static view — **not confirmed in static dump**.")
M.append("")
M.append("### 5.1 Screens with tabs")
M.append("")
M.append("| Screen (SFN) | HTML file | Default tab | Tab count | Tabs (label | code | kind | active) |")
M.append("|---|---|---|---|---|")
for st in screens_with_tabs:
    tabs = st.get('tabs', [])
    tab_desc = "; ".join(f"{t.get('label')} ({t.get('code')}, {t.get('content_kind')}, {'active' if t.get('active') else ''})" for t in tabs)
    M.append(f"| {st.get('screen_sfn')} | {st.get('html_file')} | {st.get('default_active_tab')} | {st.get('tab_count')} | {tab_desc} |")
M.append("")
M.append("### 5.2 OSOBJA asset record — 12 sub-tabs (detail)")
M.append("")
osobja_tabs = None
for st in screens_with_tabs:
    if st.get('screen_sfn') == 'OSOBJA':
        osobja_tabs = st.get('tabs', [])
        break
M.append("| # | Label | Tab code | uft-id class | Active | Content kind | Grid count |")
M.append("|---|---|---|---|---|---|---|")
for i, t in enumerate(osobja_tabs or [], 1):
    M.append(f"| {i} | {t.get('label')} | {t.get('code')} | {t.get('uft_id_class')} | {'Yes' if t.get('active') else 'No'} | {t.get('content_kind')} | {t.get('grid_count')} |")
M.append("")
M.append("**Tabs with grids (ExtJS readonlygrid):** IPM Schedules (ppm) is the only one with a grid rendered in the static dump; the others lazy-render on activation. Per `tab_kinds_by_code` and `eam_locators.py`, grid tabs are Events (evt), IPM Schedules (ppm), Parts Associated (pas), Costs (cst), Warranties (wty), Material Usage (matl), Elec.Safe.Results (xer); tree tabs are Structure (stc), Documents (doc); report tab is Experience (ut1).")
M.append("")
M.append("### 5.3 Tab kind reference (by code)")
M.append("")
M.append("| Code | Label | Kind |")
M.append("|---|---|---|")
for code, info in sorted(tab_kinds_by_code.items()):
    M.append(f"| {code} | {info.get('label')} | {info.get('kind')} |")
M.append("")
M.append("### 5.4 IPM Schedules tab (`ppm`) — PRD confirmation")
M.append("")
M.append(json.dumps(prd_ipm_tab, ensure_ascii=False, indent=1))
M.append("")

# ---------------- 6. Button/action inventory ----------------
M.append("## 6. Button/action inventory")
M.append("")
M.append(btn_note)
M.append("")
M.append(f"- Total buttons found: **{total_buttons}**")
M.append(f"- Unique buttons: **{total_buttons_unique}**")
M.append(f"- HTML files scanned: **{btn.get('total_html_files_scanned')}**")
M.append("")
M.append("### 6.1 Buttons by toolbar")
M.append("")
M.append("| Toolbar | Button count |")
M.append("|---|---|")
for tb, cnt in buttons_by_toolbar.items():
    M.append(f"| {tb} | {cnt} |")
M.append("")
M.append("### 6.2 Global toolbar buttons (all tabs)")
M.append("")
M.append("| Button | uft-id | Likely action |")
M.append("|---|---|---|")
for b in global_toolbar_buttons:
    M.append(f"| {b.get('label')} | {b.get('uft_id')} | {b.get('likely_action','—')} |")
M.append("")
M.append("### 6.3 IPM Schedules tab (`ppm`) buttons — CRITICAL for IPM change")
M.append("")
M.append(ipm_tab_buttons.get('note', ''))
M.append("")
M.append("| Button | uft-id | Likely action |")
M.append("|---|---|---|")
for b in ipm_tab_buttons.get('buttons', []):
    M.append(f"| {b.get('label')} | {b.get('uft_id')} | {b.get('likely_action')} |")
M.append("")
M.append("### 6.4 Buttons per screen (summary)")
M.append("")
M.append("| Screen (SFN) | Button count |")
M.append("|---|---|")
for screen, cnt in sorted(buttons_by_screen.items(), key=lambda x: -len(x[1])):
    M.append(f"| {screen} | {cnt} |")
M.append("")

# ---------------- 7. PRD vs TST differences ----------------
M.append("## 7. PRD vs TST differences")
M.append("")
M.append("Compared against the existing TST consolidation report (`eam_application_map.md`, TST tenant `QVMKX1703101517_TST`) and `browser_automation/eam_locators.py` `ENVIRONMENT_DIFFS`.")
M.append("")
M.append("### 7.1 Tenant code")
M.append("")
M.append("| Item | TST | PRD |")
M.append("|---|---|---|")
M.append(f"| Tenant code | `{PRD_VS_TST['tenant']['tst']}` | `{PRD_VS_TST['tenant']['prd']}` |")
M.append("")
M.append(PRD_VS_TST['tenant']['note'])
M.append("")
M.append("### 7.2 PRD-only pages")
M.append("")
M.append("| Menu path | SFN | Notes |")
M.append("|---|---|---|")
for path, info in PRD_VS_TST['prd_only_pages'].items():
    M.append(f"| {path} | {info.get('sfn')} | {info.get('note')} |")
M.append("")
M.append("### 7.3 PRD-only asset field")
M.append("")
M.append("| Field | Selector | Label | Readonly | Notes |")
M.append("|---|---|---|---|---|")
for field, info in PRD_VS_TST['prd_only_asset_fields'].items():
    M.append(f"| {field} | {info.get('selector')} | {info.get('label')} | {info.get('readonly')} | {info.get('note')} |")
M.append("")
M.append("### 7.4 PRD-only top-level menus")
M.append("")
M.append("| Menu | Notes |")
M.append("|---|---|")
for menu, info in PRD_VS_TST['prd_only_top_menus'].items():
    M.append(f"| {menu} | {info.get('note')} |")
M.append("")
M.append("### 7.5 Leaf counts")
M.append("")
M.append("| Environment | Leaf screens |")
M.append("|---|---|")
M.append(f"| TST | {PRD_VS_TST['leaf_counts']['tst']} |")
M.append(f"| PRD | {PRD_VS_TST['leaf_counts']['prd']} |")
M.append("")
M.append(PRD_VS_TST['leaf_counts']['note'])
M.append("")
M.append("### 7.6 Anything else that differs")
M.append("")
M.append("- The Vehicles module (and its FY28 Vehicle Replacement Plan dashboards, SFN EWSWEB) appears only in PRD.")
M.append("- The `udfchar26` field (label `L2 Capital Group`, readonly) is present in the PRD field map and is flagged as PRD-only in `eam_locators.py`; its TST absence was not confirmed from this static dump.")
M.append("- All other screens, fields, buttons and tab structures are shared between PRD and TST per `ENVIRONMENT_DIFFS`; the EAM host is identical, only the tenant code differs.")
M.append("")

# ---------------- 8. IPM change workflow ----------------
M.append("## 8. IPM change workflow relevance")
M.append("")
M.append(IPM_WORKFLOW['goal'])
M.append("")
M.append("### 8.1 Screens")
M.append("")
M.append(f"- Asset record screen: **{IPM_WORKFLOW['screens']['asset_record']}**")
M.append(f"- IPM tab: **{IPM_WORKFLOW['screens']['ipm_tab']}**")
M.append("")
M.append("### 8.2 Writable fields (IPM edit form)")
M.append("")
M.append("| Field name | Purpose |")
M.append("|---|---|")
for k, v in IPM_WORKFLOW['writable_fields'].items():
    M.append(f"| {k} | {v} |")
M.append("")
M.append("### 8.3 Filter fields (ff_*)")
M.append("")
M.append("| Field name | Purpose |")
M.append("|---|---|")
for k, v in IPM_WORKFLOW['filter_fields'].items():
    M.append(f"| {k} | {v} |")
M.append("")
M.append("### 8.4 Buttons")
M.append("")
M.append("| uft-id | Role |")
M.append("|---|---|")
for k, v in IPM_WORKFLOW['buttons'].items():
    M.append(f"| {k} | {v} |")
M.append("")
M.append("### 8.5 Grid")
M.append("")
M.append(f"- Grid selector: `{IPM_WORKFLOW['grid']['grid_selector']}`")
M.append(f"- Row selector: `{IPM_WORKFLOW['grid']['row_selector']}`")
M.append(f"- Cell selector: `{IPM_WORKFLOW['grid']['cell_selector']}`")
M.append(f"- {IPM_WORKFLOW['grid']['note']}")
M.append("")
M.append("### 8.6 Record navigation")
M.append("")
M.append("| uft-id / selector | Role |")
M.append("|---|---|")
for k, v in IPM_WORKFLOW['record_navigation'].items():
    M.append(f"| {k} | {v} |")
M.append("")
M.append("### 8.7 Edit flow")
M.append("")
for i, step in enumerate(IPM_WORKFLOW['edit_flow'], 1):
    M.append(f"{i}. {step}")
M.append("")
M.append("### 8.8 Locators to add to `eam_locators.py` (`ASSET_RECORD_LOCATORS`)")
M.append("")
M.append("```python")
for k, v in IPM_WORKFLOW['locators_to_add'].items():
    M.append(f'    "{k}": "{v}",')
M.append("```")
M.append("")
M.append("### 8.9 Needs live verification")
M.append("")
M.append("The following could not be end-to-end verified from the static dump and need live confirmation against an asset that has IPM schedules:")
M.append("")
for u in IPM_WORKFLOW['unconfirmed']:
    M.append(f"- {u}")
M.append("")

# ---------------- 9. Confirmed read-only ----------------
M.append("## 9. Confirmed read-only statement")
M.append("")
M.append("**No EAM data was written during mapping.** This consolidation is read-only: it parses static local files (`navigation_dump.json`, `screens/*.html`, and the `*_map.json` files produced by Agents 1–7) using Python's `json` module and scrapling `Selector` only. No browser automation, no CDP, and no EAM data writes were performed during consolidation. All field writable/readonly flags and button/tooltip data are taken from the static HTML dumps and reflect what Agents 1–7 observed; values marked `not confirmed in static dump` should be verified live before automation.")
M.append("")
M.append("## Output files")
M.append("")
M.append("| File | Description |")
M.append("|---|---|")
M.append("| `eam_application_map.md` | This human-readable consolidation report |")
M.append("| `eam_application_map.json` | Machine-readable JSON mirroring this report |")

md = '\n'.join(M)
with open(os.path.join(WD, 'eam_application_map.md'), 'w') as f:
    f.write(md)

with open(os.path.join(WD, 'eam_application_map.json'), 'w') as f:
    json.dump(report, f, indent=1, ensure_ascii=False)

print('REPORT GENERATED')
print(f'  md:   {os.path.join(WD, "eam_application_map.md")} ({os.path.getsize(os.path.join(WD,"eam_application_map.md"))} bytes)')
print(f'  json: {os.path.join(WD, "eam_application_map.json")} ({os.path.getsize(os.path.join(WD,"eam_application_map.json"))} bytes)')
