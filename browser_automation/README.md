# Playwright webpage interaction

This standalone Python utility opens a supplied HTTP(S) page, optionally performs
selector-based waits, fills, and clicks, then prints the visible page text and
links as JSON. It does not change the exported n8n workflows.

## Setup

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r browser_automation/requirements.txt
python -m playwright install chromium
```

## Examples

```sh
python3 -m browser_automation.scrape --url "https://example.com"
TARGET_URL="https://example.com" python3 -m browser_automation.scrape
python3 -m browser_automation.scrape \
  --url "https://example.com/search" \
  --wait-for "input[name=q]" \
  --fill "input[name=q]=work orders" \
  --click "button[type=submit]"
```

## Interactive locator mapping

Launch Playwright Codegen with the EAM login page:

```sh
.venv/bin/python -m browser_automation.map_page \
  "https://se2.eam.hxgnsmartcloud.com/web/base/logindisp?tenant=QVMKX1703101517_TST"
```

Or use the launch script (accepts `TST` or `PRD`, plus an optional tenant code):

```sh
./launch_codegen.sh          # TST (default)
./launch_codegen.sh PRD      # Production
./launch_codegen.sh TST MY_TENANT
```

Codegen opens a browser and the Playwright Inspector. Sign in manually, then
interact with the EAM page; the Inspector shows generated Python actions and
locators as you explore. Copy only the needed locators into the scraper. The
generated code is displayed by Codegen and is not automatically saved.

Use only with pages you are authorized to access. Click actions can submit forms
or otherwise change remote state, so provide `--click` only when that action is
intended. Do not pass passwords or other secrets as command-line arguments.

## Export Work Orders (New Download-Based Method)

The recommended way to export work orders is to use the download-based method
which clicks the export button in EAM and downloads the XLSX directly:

```sh
python eam_export.py --include-workorders --use-download --output workorders.xlsx
```

This follows the actual workflow:
1. Navigate to EAM login page
2. SSO login via Microsoft Entra ID
3. Navigate to COMMON page
4. Click the "Work Orders" tab
5. Click the refresh button (`#button-1054`) — "My Work Monitor" is the EAM default
6. Click the export button (`#button-1133`) to download the XLSX

> **Note:** the export button is `#button-1133` (not `#button-1131`). The Dataspy
> dropdown step is no longer needed because "My Work Monitor" is now the default view.

## Environments (TST / PRD)

The EAM host is the same for every environment — only the tenant code on the
login URL differs:

| Environment | Tenant code |
| ----------- | ----------- |
| `TST`       | `QVMKX1703101517_TST` |
| `PRD`       | `QVMKX1703101517_PRD` |

Select one with `--environment` (or `--env`):

```sh
python eam_export.py --environment PRD --include-workorders --use-download --output prd.xlsx
python eam_export.py --env TST --include-workorders --use-download --output tst.xlsx
```

A site provisioned with a different tenant code can be targeted directly:

```sh
python eam_export.py --environment PRD --tenant MY_TENANT --include-workorders --use-download
```

The Work Order Monitor exposes the same switch in the **EAM Interactive Export**
panel (an environment dropdown plus an editable tenant field). The local server
also publishes the resolved configuration:

```sh
curl http://localhost:8765/environments
```

### PRD field differences

PRD exposes many more columns than TST. Unknown headers are **preserved**
rather than dropped: they are slugified into internal field names
(`Purchase Order Number` → `purchase_order_number`) and written back out with
a readable label. Known fields keep their original EAM labels.

### PRD vs TST — the complete difference list

Both tenants were mapped side by side with the same script (menu tree, page
DOM, and raw exported XLSX headers). The two environments are almost
identical — **only two differences exist**:

| # | Difference | Detail |
| - | ---------- | ------ |
| 1 | **PRD-only page** | `Work > Setup > Archived Events` — SFN `WSJOBA`, menu class `uft-id-menuitem-wsjoba-wsjoba`. 242 PRD menu leaves vs 241 in TST; the other 241 are identical with no SFN changes. |
| 2 | **PRD-only field** | `udfchar26` — an extra unlabelled text input on the Assets (`OSOBJA`) record form. |

Everything else matches exactly:

- **Exported columns are identical** — 20 work-order columns and 17 raw asset
  columns in both environments (23 in the combined file).
- **Page DOMs match** for `WSJOBS`, `OSOBJA`, `SSRECV`, `SSPART` and `PSPORD`
  — same fields, buttons, tabs and grid labels.
- PRD additionally exposes a 7th top-level menu, **Vehicles**, which is
  irrelevant to the work-order export pipeline and is not mapped further.

These differences are recorded in `eam_locators.py`:

```python
from eam_locators import ENVIRONMENT_DIFFS, get_environment_diffs, ARCHIVED_EVENTS_LOCATORS

get_environment_diffs("PRD")["pages"]        # {'Work > Setup > Archived Events': {...}}
get_environment_diffs("PRD")["asset_fields"] # {'udfchar26': "input[name='udfchar26']"}
```

`ARCHIVED_EVENTS_LOCATORS` holds the `WSJOBA` page selectors. Note that this
page is unusual: it does **not** live in a tab iframe. Its content is
injected into the main shell as `div#wsjoba-<n>` (class `uft-screen`), and
its request URL carries no `SYSTEM_FUNCTION_NAME` parameter — so the usual
`get_frame_by_sfn()` lookup cannot resolve it.

## Asset Record (PRD)

The asset **list** page (`ASSET_LOCATORS`) is only half the story. Opening a
single asset switches the screen into **record view**, which exposes the
asset's full detail set across 12 tabs.

### The way in

```
Assets tab  →  click a row in the asset grid  →  click "Expand Left"
```

- The asset grid's **column 0** is the `Asset` code. Click any cell in it.
- The first two rows are placeholders (`-NOT APPLICABLE`, `-UNKNOWN`) — skip
  them.
- **"Expand Left"** (`a.uft-id-collapseleft`) slides the record panel in.
  **"Expand Right"** (`a.uft-id-collapseright`) is the inverse and collapses
  the record back to the list. (Note: on the *list* page, "Expand Right"
  instead reveals the grid toolbar that holds the export button.)
- The record header uses three classes: `.pagetitle`, `.recordcode`,
  `.recorddesc`.

```python
from eam_export import EAMExporter

exporter = EAMExporter(base_url=None, headless=False,
                       cdp_endpoint="http://127.0.0.1:9222",
                       environment="PRD")
frame = await exporter.navigate_to_assets()
await exporter.open_asset_record(asset_code="26588", frame=frame)
await exporter.open_asset_record_tab(frame, "evt")   # Events tab
```

### Record View — 42 fields

All 42 visible fields are listed in `ASSET_RECORD_LOCATORS["record_fields"]`
as `name -> (label, readonly)`. Highlights:

| Field | Label | Notes |
| ----- | ----- | ----- |
| `organization` | Organization | read-only |
| `equipmentno` / `equipmentdesc` | — | read-only, no label |
| `assetstatus` | Status | |
| `cust_1_CHAR_OBJ_EQ-0045UM` | Maintenance Status | read-only |
| `category` | Equipment Model | |
| `class` | Description Code | |
| `department` | Service Contact | |
| `serialnumber` | Serial Number | |
| `manufacturer` | Manufacturer | |
| `commissiondate` | Commission Date | |
| `equipmentvalue` | Purchase Price | |
| `purchaseorder` | Purchase Order # | |
| `udfnum01` / `udfnum02` | FAR (FPIM) Price / NBV | read-only |
| `location` | Location (Site-Bld-Flr) | |
| `parentasset` | Parent Asset | |
| `cust_1_RENT_OBJ_EQ-0045BATMA` | Main Battery Part# | |
| `cust_1_CHAR_OBJ_EQ-0045BATTY` | Battery Type/Capacity | |
| `cust_1_NUM_OBJ_EQ-0045BATEN` | Batt. Endurance (hrs) | |
| `cust_1_DATE_OBJ_EQ-0045BATRE` | Last Battery Replace | |

> **Watch the `EQ` vs `AM` prefix.** EAM's custom-field names embed the
> entity type: `cust_1_RENT_OBJ_EQ-0045BATMA` (equipment) vs
> `cust_1_RENT_OBJ_AM-0045CAT1` (asset). A typo here fails silently — the
> field simply isn't found — so verify names against a live map rather than
> transcribing them by eye.

### The 11 sub-tabs

Each tab owns **its own table component** — they are *not* the shared
`readonlygrid-` panel, so each needs its own selector. Tab anchors carry a
stable `uft-id-tab-<code>` class.

| Code | Tab | Table | Columns |
| ---- | --- | ----- | ------- |
| `cmt` | Comments | empty-grid marker | — |
| `evt` | Events | grid | 11 |
| `ppm` | IPM Schedules | grid | 19 |
| `pas` | Parts Associated | grid | 7 |
| `cst` | Costs | grid | 12 |
| `wty` | Warranties | grid | 11 |
| `matl` | Material Usage | grid | 9 |
| `stc` | Structure | treegrid | 3 |
| `doc` | Documents | treegrid | — |
| `ut1` | Experience | **Cognos report iframe** | — |
| `xer` | Elec.Safe.Results | grid | 31 |

Column names per tab are in `ASSET_RECORD_LOCATORS["grid_columns"]`; the
filter-row inputs (`ff_<column>`) are in `["filter_fields"]`.

**Experience is not an EAM table at all.** It embeds an external Cognos
report in a nested iframe (`iframe[src*='runtabreport']`) pointing at
`prd-ase2-cognosgw.eam.hxgnsmartcloud.com`. Its data is only reachable
through Cognos, not through EAM's grid DOM.

## Session Reuse (Connect to Existing Browser)

You can connect to an already-running Chrome browser to reuse an existing EAM session:

1. Start Chrome with remote debugging enabled:
   ```sh
   chrome --remote-debugging-port=9222 --user-data-dir=/tmp/chrome-eam
   ```

2. Sign in to EAM in that Chrome window

3. Run the export with CDP endpoint:
   ```sh
   python eam_export.py --include-workorders --use-download --cdp-endpoint http://localhost:9222 --output workorders.xlsx
   ```

## Local HTTP Server for Browser-Triggered Exports

Run a local server that the Work Order Monitor can call to trigger exports:

```sh
python eam_server.py --port 8765
```

Then in the Work Order Monitor (Import & Data tab), click "Run Playwright Export" - it will attempt to call the local server first, and fall back to showing the manual command if the server isn't running.

The server writes two files next to `eam_server.py`:
- `eam_export_workorders.xlsx` — the raw file downloaded straight from EAM
- `eam_export.xlsx` — the combined export (Work Orders + Assets sheets) with
  EAM-style column headers, ready for the Work Order Monitor to import

### Server endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/export` | Starts an export in the background, returns `202` immediately |
| `GET` | `/status` | Returns the current export state (`idle`/`running`/`done`/`failed`) |
| `GET` | `/download` | Returns the finished XLSX file (only when status is `done`) |
| `GET` | `/cdp-status` | Reports whether Chrome is reachable, plus `signedIn` and `sessionDetail` |
| `POST` | `/connect` | Navigates the browser to the EAM login page (`{"loginUrl": "..."}`) |
| `POST` | `/disconnect` | Closes the EAM/SSO tabs and clears the EAM/SSO cookies |

The browser polls `/status` every 2 seconds after starting an export. When the
status flips to `done` it fetches `/download` and imports the file into the
monitor automatically — no manual file picker needed. If the export fails, the
error is shown in the EAM log panel.

`/connect` and `/disconnect` manage the browser session without touching the
browser process itself, so the persistent Chrome profile survives. `/connect`
reuses an existing EAM, sign-in or blank tab when there is one.

## Work Order Monitor Integration

The Import & Data tab now has:
- **🔗 Connect to EAM (Keep Session Alive)** - Points the container's browser at the EAM login page and expands the **embedded Remote Browser Console** right in the page, so you can sign in without leaving the monitor
- **Remote Browser Console** - A live noVNC view of the container's browser, served same-origin from the monitor under `/novnc/`. It stays connected while you switch views or collapse the panel, and auto-reconnects after a network blip. **🗗 Open in New Window** opens the classic console at `http://<host>:6080/vnc.html` as a fallback
- **❌ Cancel Connection** - Ends the EAM session: closes the EAM/SSO tabs and clears the EAM/SSO cookies
- **📍 Launch Interactive Mapper** - Opens Playwright Codegen for locator mapping
- **▶ Run Playwright Export** - Triggers export via local server, waits for it to finish, then downloads and imports the file automatically
- **📥 Import Downloaded XLSX** - Manually imports a previously exported file
- **Headless Mode** - Run browser in background
- **Use Existing Session** - Connect to Chrome via CDP (requires Chrome started with --remote-debugging-port=9222)

## Docker Deployment

The whole stack (browser, export server, and web UI) can be run with Docker
Compose on any machine — no Python, Playwright, or Chrome installation
required on the host:

```sh
cp .env.example .env
docker compose up -d --build
```

Open the monitor at `http://<host>:8080/`, go to **Import & Data**, and click
**Connect to EAM** — the embedded console (proxied from the monitor's own
origin at `/novnc/`) opens in the page and you sign in there. The popup
console at `http://<host>:6080/vnc.html` is still available via the
**🗗 Open in New Window** button.

See [DOCKER.md](../DOCKER.md) for the full deployment guide, configuration
reference, and troubleshooting.
