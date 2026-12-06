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
- [ ] **#3** Confirm `uft-id-saverec` vs `uft-id-saverec` — which is the IPM-grid
  submit vs the record save.

Related files: `browser_automation/eam_export.py` (`change_ipm_schedules`),
`browser_automation/eam_locators.py` (`ASSET_RECORD_LOCATORS`),
`eam_mapping/IPM_LOCATORS_FOUND.md`.

## EAM Application Mapping — Remaining WSJOBS Tabs

The live WSJOBS deep-dive (`eam_mapping/map_workorder_screen.py`) captured 7 of 13
tabs before getting stuck on `tou` (mask not clearing). Remaining:

- [ ] **#4** Capture `tou` — Tools Usage
- [ ] **#5** Capture `aco` — Additional Costs
- [ ] **#6** Capture `clo` — Closing
- [ ] **#7** Capture `doc` — Documents
- [ ] **#8** Capture `cst` — Cost Summary
- [ ] **#9** Capture `xer` — Elec.Safe.Results

Related files: `eam_mapping/map_workorder_screen.py`,
`eam_mapping/screens/wso_*.html`, `eam_mapping/workorder_tab_analysis.json`.

## Potential Follow-On Work

- [ ] **#10** Add WSJOBS locators to `browser_automation/eam_locators.py`
  (mirroring the IPM locator pattern) — useful if work-order automation is
  built next.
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
- Live WSJOBS deep-dive: 7 of 13 tabs captured and analyzed.
- Commit `4003698` pushed to `origin/docker`.
