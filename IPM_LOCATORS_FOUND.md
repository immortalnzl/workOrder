# IPM Change — Locator Mapping Report (live, TST)

Source: live introspection of the running Chromium container (CDP `http://localhost:9222`), EAM tenant `QVMKX1703101517_TST`, page `/web/base/COMMON` (Assets | Record View). All selectors verified against the live OSOBJA asset-record iframe.

## 1. Asset record tabs (inside the OSOBJA iframe)

Each tab carries a stable `uft-id-tab-<code>` class. Clicking a tab lazy-renders its panel (ExtJS), so a tab's grid/fields only exist in the DOM after it is activated.

| Code | Label | Notes |
|------|-------|-------|
| `hdr` | Record View | Active by default; holds the 42 record fields |
| `cmt` | Comments | |
| `evt` | Events | grid |
| `ppm` | IPM Schedules | ← target for IPM changes; grid + Edit/Add PM/Submit toolbar |
| `pas` | Parts Associated | grid |
| `cst` | Costs | grid |
| `wty` | Warranties | grid |
| `matl` | Material Usage | grid |
| `stc` | Structure | tree |
| `doc` | Documents | tree |
| `ut1` | Experience | Cognos report (nested iframe) |
| `xer` | Elec.Safe.Results | grid |

Selector pattern: `[class*='uft-id-tab-<code>']` e.g. `[class*='uft-id-tab-ppm']`.

## 2. Asset record toolbar buttons (Record View / IPM grid)

| `uft-id` | Tooltip / text | Role |
|----------|----------------|------|
| `uft-id-saverec` | Save Record (Ctrl+S) | save the record |
| `uft-id-newrec` | New Record / Add PM | new record or add IPM (context-dependent) |
| `uft-id-deleterec` | Delete Record / Delete PM | |
| `uft-id-nextrec` | Next Record (Ctrl+Down) | |
| `uft-id-copyrec` | Copy Record (Ctrl+F) | |
| `uft-id-resetrec` | Reset Screen (Ctrl+R) | |
| `uft-id-collapseleft` | Expand Left (Alt+Left) | opens record panel from list |
| `uft-id-collapseright` | Expand Right (Alt+Right) | collapses record panel |
| `uft-id-split` | Split View (Ctrl+Home) | |
| `uft-id-edit` | Edit | edit selected IPM schedule row (IPM grid) |
| `uft-id-savere` | Submit | save IPM grid edits (IPM grid) |
| `uft-id-runfil` | Run Filter | run grid filter |
| `uft-id-clearf` | Clear Filter | clear grid filter |
| `uft-id-gridex` | Save Grid To Excel | export grid |
| `uft-id-tablist` | Tabs | open tab list |
| `uft-id-ok` / `uft-id-more` | | dialog OK / more |

## 3. Record View fields (42 fields on the `hdr` tab)

IPM-relevant fields found on Record View:
- `cust_1_RENT_OBJ_AM-0045IPM` — IPM code (value `1` on the inspected asset)
- `cust_1_RENT_OBJ_AM-0045IMP1` — IPM-related (value `1`)
- `cust_1_RENT_OBJ_AM-0045IPAM` — IPAM code
- `duedate`, `dateoflastwo`, `datedeactivated` — date fields
- `commissiondate`, `purchasedate` — dates

Other key fields: `organization`, `equipmentno`, `equipmentdesc`, `assetstatus`, `operationalstatus`, `ownershiptype`, `category`, `class`, `department`, `model`, `serialnumber`, `manufacturer`, `location`, `parentasset`, `serialnumber`, `costcode`, `safety`, `udfchar01` (Requested Status).

## 4. IPM Schedules grid (`ppm` tab)

Grid columns (from `eam_locators.py` `grid_columns.ppm`, confirmed by live filter fields `ff_*`):
`IPM, Custom IPM Description, Description, Work Order Org., Service Contact, Location, Location Org., Perform Every, Period UOM, Due Date, Work Order, Updated, IPM Type, WO IPM Class, RC Code, Assigned To, Date Deactivated, Date of Last WO, Set ID`

Live filter fields confirm: `ff_duedate`, `ff_updated`, `ff_datedeactivated`, `ff_dateoflastwo`.

## 5. Main EAM shell tab strip (outside the iframe, on /web/base/COMMON)

Tabs: START CENTRE, Assets (active), PO Receipts, Parts, Purchase Orders, Work Orders. The "Assets" tab must be active before opening an asset record.

## 6. IPM change edit flow (derived)

1. Ensure EAM shell on COMMON, click **Assets** tab.
2. Open an asset record by code (click row → **Expand Left** `uft-id-collapseleft`).
3. Click **IPM Schedules** tab `[class*='uft-id-tab-ppm']`.
4. In the IPM grid, locate the row whose **IPM** column = current IPM code.
5. Select the row → click **Edit** (`uft-id-edit`) → the edit form renders.
6. Set **IPM code** and **Due Date** (and other fields) to the new values.
7. Click **Submit** (`uft-id-savere`) to save, or **Add PM** (`uft-id-newrec`) to create a new IPM schedule.

## 7. Needs live verification

- IPM grid row/cell selectors (`tr.x-grid-row`, `td.x-grid-cell`) — grid renders but the inspected asset had **0 IPM schedules**, so row selection/edit could not be end-to-end verified. Verify against an asset that has IPM schedules.
- The IPM edit form field names after clicking Edit (not captured — the edit dialog didn't open in inspection). Capture by clicking Edit on a real IPM row.
- `uft-id-savere` vs `uft-id-saverec`: confirm which is the IPM-grid submit vs record save.
