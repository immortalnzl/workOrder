# To-Do List

## IPM Change Workflow — Live Verification (blocking de-risk)

These three items from `eam_mapping/eam_application_map.md` §8.9 could not be
end-to-end verified from static HTML dumps and need a live EAM session with an
asset that actually has IPM schedules:

- [ ] **#1** Live-verify IPM grid row/cell selectors (`tr.x-grid-row`, `td.x-grid-cell`)
  against an asset that has IPM schedules. The inspected asset had 0 IPM schedules,
  so row selection + Edit were never exercised against a populated grid.
- [ ] **#2** Capture IPM edit form field names after clicking Edit. The edit dialog
  didn't open in the static dump, so `input[name='pmschedule']` /
  `input[name='duedate']` were not confirmed live.
- [ ] **#3** Confirm `uft-id-savere` vs `uft-id-saverec` — which is the IPM-grid
  submit vs the record save. **Fixed in code**: `ipm_save_button` now uses `uft-id-savere`.

Related files: `browser_automation/eam_export.py` (`change_ipm_schedules`),
`browser_automation/eam_locators.py` (`ASSET_RECORD_LOCATORS`),
`eam_mapping/IPM_LOCATORS_FOUND.md`.

## EAM Application Mapping — Remaining WSJOBS Tabs

The live WSJOBS deep-dive (`eam_mapping/map_workorder_screen.py`) captured 7 of 13
tabs before getting stuck on `tou` (mask not clearing). Remaining:

- [x] **#4** Capture `tou` — Tools Usage
- [x] **#5** Capture `aco` — Additional Costs
- [x] **#6** Capture `clo` — Closing
- [x] **#7** Capture `doc` — Documents
- [x] **#8** Capture `cst` — Cost Summary
- [x] **#9** Capture `xer` — Elec.Safe.Results

**COMPLETED 2026-12-08**: All 13 tabs captured via Playwright direct CDP connection.
Files in `eam_mapping/screens/wso_<code>_<label>_WSJOBS.html`.

Related files: `eam_mapping/map_workorder_screen.py`,
`eam_mapping/screens/wso_*.html`, `eam_mapping/workorder_tab_analysis.json`.

## Potential Follow-On Work

- [ ] **#10** Add WSJOBS locators to `browser_automation/eam_locators.py`
  (mirroring the IPM locator pattern) — useful if work-order automation is
  built next. **Partially done**: `WorkOrderLocators.record_tabs` in `locators.py` already has all 13 tabs.
- [ ] **#11** Build work-order create/edit automation via CDP (similar pattern
  to the IPM Change workflow), reusing the mapped WSJOBS fields/buttons.
- [ ] **#12** Consider adding a work-order section to the monitor UI
  (`work-order-monitor 22 1.html`) alongside the existing IPM Change section.

## Completed (committed & pushed on `docker`)

- IPM Change workflow: backend (`/export` action=`ipm_change`), browser
  automation, locators, monitor UI, CLI wrapper, shared spec.
- EAM Application Mapping: all 8 agents per `MAPPING_SPEC.md` (7 modules, 77
  screens, 387 iframes, 23,063 fields, 9,794 buttons), consolidated in
  `eam_application_map.md/.json`.
- Live WSJOBS deep-dive: **13 of 13 tabs captured and analyzed** (was 7/13).
- Commit `4003698` pushed to `origin/docker`.
- **Code fixes this session:**
  - `browser_automation/locators.py`: Fixed `ipm_save_button` to use `uft-id-savere` (Submit) instead of `uft-id-saverec` (Record Save)
  - `browser_automation/navigator.py`: Added `open_work_order_record_tab()` method for WSJOBS tab navigation
  - `browser_automation/browser_service.py`: Added missing `import json` for `_cdp_json()`
  - `browser_automation/browser_service.py`: `navigate_to_screen()` now auto-extracts eamid by clicking top-level tab
  - `docker-compose.yml` / `.env`: Chromium no longer auto-loads EAM login URL (starts blank)
  - `chrome-entrypoint.sh`: EAM_LOGIN_URL defaults to empty

## Current Known Limitations

- **Connection pool stale** (Issue #9): `/navigate` endpoint works once after eam-server restart, then fails. Use Playwright directly for multi-screen testing, or restart eam-server between calls.
- **IPM live verification** (Items #1-3): Still need asset with IPM schedules to verify grid row selection, edit form fields, and save behavior.
- **Asset search field**: Added `list_grid_search_field` selector in locators and search logic in navigator, but exact working selector needs to be identified by inspecting the live EAM asset grid toolbar.
