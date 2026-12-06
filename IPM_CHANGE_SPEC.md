# IPM Change Workflow — Shared Spec

All 4 agents implement this feature together. They must agree on one contract:
**spreadsheet format** <-> **locators** <-> **browser automation** <-> **UI**.

## Goal
From the monitor UI, upload a spreadsheet of assets with current/new IPM codes and dates. For each asset, drive the EAM browser (via the existing Chromium container + CDP), open the asset record iframe, go to the **IPM Schedules** tab, and update the IPM code/date. Return a result spreadsheet showing success/failure per asset.

## Constraint: NO EAM API access
EAM has no REST API we can call. Everything must be done through **browser UI automation** (CDP/Playwright): clicking buttons, navigating tabs, filling fields inside iframes. Do NOT attempt to call EAM backend APIs.

## Target environment
TST (`QVMKX1703101517_TST`) by default; PRD supported the same way via `/environments`.

## 1. Spreadsheet format (input & output)

Input sheet name: `IPM Changes` (first sheet used otherwise).
Required columns (header names case-insensitive, trimmed):
- `Asset Number` (or `asset_number`, `asset`) — the asset code to open
- `Current IPM` (or `current_ipm`) — expected current IPM code; used to verify before changing
- `New IPM Code` (or `new_ipm_code`, `new_ipm`) — the IPM code to set
- `New IPM Date` (or `new_ipm_date`) — date to set (YYYY-MM-DD)
- Optional: `Notes`

Output sheet name: `IPM Results`. Columns:
- `Asset Number`, `Current IPM`, `New IPM Code`, `New IPM Date`, `Status` (OK/FAILED), `Error Message`, `Notes` (copied from input)

## 2. Backend (eam_server.py) — NO new HTTP endpoints

Per the "no API access" constraint, do NOT add new REST endpoints. Instead:
- Add an `ipm_change.py` module (or function in eam_export.py) that contains the IPM change processing logic.
- It can be invoked by the existing `/export` endpoint when it receives `{"action": "ipm_change", ...}` with the spreadsheet data, OR imported directly.
- Job state can live in memory (IPM_JOB_STATE dict) if the existing /export is extended.
- Credentials fall back to `EAM_USERNAME`/`EAM_PASSWORD` env vars.
- CDP endpoint default = `http://chromium:9223` inside Compose.

Files are stored under `EXPORT_DIR/ipm_changes/<job_id>_input.xlsx` and `_result.xlsx`.

## 3. Browser automation (eam_export.py / ipm_change.py)

Reuse the existing `EAMExporter` pattern:
- Connect over CDP to the shared Chromium (session reuse — do NOT kill Chrome)
- `ensure_signed_in(username, password)` — reuse existing EAM session or SSO
- Navigate to Assets tab (`OSOBJA` sfn), open each asset record by code
- Open the **IPM Schedules** tab (tab code `ppm`)
- Read current IPM code/date from the grid row matching `Current IPM`
- Update to `New IPM Code` / `New IPM Date`
- Save; record OK/FAILED per asset
- Write result XLSX to `EXPORT_DIR/ipm_changes/<job_id>_result.xlsx`

Do NOT close the browser on exit (disconnect only) so the signed-in session persists.

## 4. Locator naming (eam_locators.py)

Add to `ASSET_RECORD_LOCATORS`:
- `ipm_edit_button` — button to edit an IPM schedule row (tooltip/data-qtip or uft-id)
- `ipm_save_button` — save button for IPM edit
- `ipm_cancel_button` — cancel
- `ipm_code_field` — input for IPM code
- `ipm_date_field` — input for IPM date
- `ipm_grid_row` — selector for a single row in the IPM Schedules grid
- `ipm_grid_cell` — cell within a row (by column index)

The IPM Schedules tab already exists as `tabs.ipm_schedules = "IPM Schedules"` with tab code `ppm` in `tab_kinds`. Grid columns are already listed under `grid_columns.ppm`.

## 5. UI contract (work-order-monitor 22 1.html)

Add an **IPM Change** section in the **Import & Data** panel:
- Option selector: "IPM Change" (radio/button next to existing export options)
- File input: choose the IPM changes spreadsheet
- **Run IPM Change** button -> POST to existing /export endpoint with `action: "ipm_change"` and spreadsheet data (base64 or parsed JSON), OR connect directly to CDP WebSocket
- Status polling / results display
- **Download Results** button -> GET result XLSX
- Results table (done/total, per-asset OK/FAILED)

## Constraints
- Chrome 136+: DevTools bound to loopback only — use the CDP proxy port 9223 (`http://chromium:9223` inside Compose).
- The EAM shell holds long-lived connections; use `domcontentloaded` not `networkidle`, and treat networkidle timeouts as non-fatal.
- ExtJS full-screen `div.x-mask` intercepts clicks — wait for mask to clear before clicking; fall back to `force=True`.
- Asset record tabs live inside the OSOBJA iframe; each tab has its own grid. Switch tabs by `[role=tab][class*='uft-id-tab-<code>']`.
- Do not commit credentials. `.env` is git-ignored.
