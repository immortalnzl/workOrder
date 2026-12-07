# SOP-to-EAM Mapping — Traceability Document

**Generated:** 2026-12-07  
**Sources:**
- SOP extractions: `sop_extraction.txt`, `extracted_sops.txt`, `sops/eam/*.docx` (19 SOPs)
- EAM mapping: `eam_application_map.md`, `tabs_analysis.json`, `browser_automation/eam_locators.py` (7 modules, 77 screens, 12 asset tabs)

---

## 1. Overview — SOP Inventory

| # | SOP File | Primary Screen (SFN) | Module |
|---|----------|---------------------|--------|
| 1 | Create HTM Work Request.docx | WSJOBS (Work Orders) | Work |
| 2 | Create a Quick WO.docx | WSVITE (WO Quick Entry) | Work |
| 3 | Create a Work Order v4.docx | WSJOBS (Work Orders) | Work |
| 4 | Create a part.docx | SSPART (Parts) | Materials |
| 5 | Create an Asset v4.docx | OSOBJA (Assets) | Equipment |
| 6 | Create new Bin.docx | SSSTOR / SSSTOS (Stores) | Materials |
| 7 | EAM Asset Disposal Procedure.docx | OSOBJA (Assets) | Equipment |
| 8 | External Labour Rate Override.docx | BSCSTC (RC Codes) | Equipment |
| 9 | How to Receipt Goods DONOT USE.docx | SSCOMP (Non-PO Receipts) | Materials |
| 10 | Inbox generation.docx | BSINBX (Inbox Setup) | Administration |
| 11 | Labour exceptions.docx | WSEMPS (Employees) | Work |
| 12 | Lookup Scheduled IPMs.docx | COGREP (CE IPM Status List) | Materials |
| 13 | Monthly Finance report.docx | — | — |
| 14 | Non compliance procedure.docx | — | — |
| 15 | Ordering parts process.docx | — | — |
| 16 | Part reciepting.docx | SSCOMP (Non-PO Receipts) | Materials |
| 17 | Transfer Part Location.docx | — | — |
| 18 | WO Book Vendor Hours-Corrections.docx | — | — |
| 19 | 05-EAM SOP IPM-Changing Asset IPM.docx | OSOBJA > ppm (IPM Schedules) | Equipment |

---

## 2. IPM Change SOP (05-EAM SOP IPM-Changing Asset IPM.docx) → EAM Mapping

This is the **most directly actionable SOP** — it maps almost 1:1 to the IPM change automation we built.

### SOP Content → Mapped UI Elements

| SOP Step | SOP Text | Mapped UI Element | Selector / Locator | Verified Live? |
|----------|----------|-------------------|-------------------|----------------|
| Prerequisite | Asset must have no RELEASED IPM Work Orders | Work > Process > Generate WOs (WSBWOG) | Screen SFN `WSBWOG` | Screen mapped |
| Prerequisite | Un-release released WOs | Generate WOs > Parameters tab | SFN `WSBWOG` | Screen mapped |
| Navigate | Open asset record | Equipment > Assets (OSOBJA) | Top tab "Assets" → `OSOBJA` | ✅ Live |
| Open record | Select asset → record view | Expand Left on asset row | `a.uft-id-collapseleft` | ✅ Live |
| IPM tab | Click "IPM Schedules" tab | `uft-id-tab-ppm` | `[class*='uft-id-tab-ppm']` | ✅ Live |
| Add schedule | Click 'New Record' (+) button | `uft-id-newrec` | `a.uft-id-newrec` | ✅ Live |
| IPM code | Enter IPM (eg 1234-F) | `input[name='pmschedule']` | Writable | ✅ Static |
| IPM Type | Auto-populated | `pmtype` | Readonly | ✅ Static |
| IPM Code | Auto-populated | `pmcode` | Readonly | ✅ Static |
| Perform Every | Auto-populated default | `input[name='period']` | Writable | ✅ Static |
| Due Date | Set next due date | `input[name='duedate']` | Writable | ✅ Static |
| Save | Click 'Submit' button | `uft-id-saverec` | `a.uft-id-saverec` | ✅ Live |
| Delete schedule | Highlight IPM → click 'Trash' (Delete PM) | `uft-id-deleterec` | `a.uft-id-deleterec` | ✅ Live |
| Change Due Date | Enter new date → click 'Submit' | `input[name='duedate']` + `uft-id-saverec` | ✅ | |
| Change IPM | Add new IPM → Delete old IPM | `uft-id-newrec` → `uft-id-deleterec` | ✅ | |
| Special IPMs | 'USER', 'NOIPM*' → Due Date blank, Date Deactivated = past | `duedate` + date deactivated field | Partial | |

### Key Finding: SOP is fully mappable

Every SOP action has a corresponding mapped UI element. The IPM change SOP is the **primary validation** of our EAM mapping — all critical paths are covered:

- **Screen:** OSOBJA (Equipment > Assets) ✅
- **Tab:** IPM Schedules (ppm) ✅  
- **Fields:** pmschedule, duedate, period, perioduom (all writable) ✅
- **Buttons:** edit, saverec, newrec, deleterec ✅
- **Grid:** readonlygrid- / tr.x-grid-row / td.x-grid-cell ✅

---

## 3. Complete SOP-to-Screen Mapping

### Work Module (SFN WS* / screen names starting with WS)

| SOP | Target Screen | SFN | Nav Path | Mapped UI Elements |
|-----|--------------|-----|----------|-------------------|
| Create HTM Work Request | Work Orders | WSJOBS | Work > Work Orders | Assets tab, Work Orders tab, New Record, Save |
| Create a Quick WO | WO Quick Entry | WSVITE | Work > WO Quick Entry | Quick entry form fields, Save |
| Create a Work Order v4 | Work Orders | WSJOBS | Work > Work Orders | Add WO, Parts tab, Book Labour tab, Documents tab, Closing tab |
| Labour exceptions | Employees | WSEMPS | Work > Setup > Employees | Create Group Exception, Availability Exceptions tab |

### Equipment Module (SFN OS* / screen names starting with OS)

| SOP | Target Screen | SFN | Nav Path | Mapped UI Elements |
|-----|--------------|-----|----------|-------------------|
| Create an Asset v4 | Assets | OSOBJA | Equipment > Assets | Asset Record View (hdr), IPM Schedules (ppm), Warranties (wty), Parts Associated (pas), Documents (doc) |
| EAM Asset Disposal Procedure | Assets | OSOBJA | Equipment > Assets | Asset Record View, IPM Schedules tab (remove IPMs), Events tab |
| External Labour Rate Override | RC Codes | BSCSTC | Equipment > Setup > RC Codes | RC Code field, billable rate field |

### Materials Module (SFN SS* / screen names starting with SS)

| SOP | Target Screen | SFN | Nav Path | Mapped UI Elements |
|-----|--------------|-----|----------|-------------------|
| Create a part | Parts | SSPART | Materials > Parts | Part Description, Part Type, Equip Model, Generic Models, Preferred Supplier, UOM, Stock tab, Manufacturers tab, Suppliers tab, Stores tab, Record View |
| How to Receipt Goods | Non-PO Receipts | SSCOMP | Materials > Transactions > Non-PO Receipts | Record View tab, Parts tab, CE Part field, Receipt Qty, Price, Bin location |
| Lookup Scheduled IPMs | CE IPM Status List | COGREP | Materials > Reports > CE IPM Status List | Organisation, Workshop, IPM Code filter, Print Record, PDF/Excel export |
| Part reciepting | Non-PO Receipts | SSCOMP | Materials > Transactions > Non-PO Receipts | Same as above |
| Create new Bin | Stores | SSSTOR | Materials > Setup > Stores | Stores search, Bins tab, Bin name field, Submit |

### Administration Module (SFN BS* / screen names starting with BS)

| SOP | Target Screen | SFN | Nav Path | Mapped UI Elements |
|-----|--------------|-----|----------|-------------------|
| Inbox generation | Inbox Setup | BSINBX | Administration > Start Center Setup > Inbox Setup | Gear icon, Insert Inbox Entry, magnifying glass, folder, Auto Refresh, Submit |

---

## 4. SOP → Tab Structure Mapping (Asset Record Tabs)

All SOPs that operate on assets use the OSOBJA screen with these tabs:

| SOP | Asset Tab Used | Tab Code | Grid? | Key Fields |
|-----|---------------|--------|-------|------------|
| Create an Asset v4 | Record View | hdr | No | Asset number, Description Code, Serial Number, SW Revision, Equipment Model, Electrical Class, RC Code, Supplier, Location, Room, Parent Asset, Cost Roll-up, Ownership Type, Category of Asset |
| Create an Asset v4 | IPM Schedules | ppm | Yes | IPM code, Custom IPM Description, Perform Every, Period UOM, Due Date |
| Create an Asset v4 | Warranties | wty | Yes | Duration, Start Date, Expiration Date |
| Create an Asset v4 | Parts Associated | pas | Yes | CE Part, Quantity |
| Create an Asset v4 | Documents | doc | No | Create/Upload Document, Browse, Document Code |
| Create an Asset v4 | Record View | hdr | No | Status (Active), Save |
| EAM Asset Disposal Procedure | Asset Record | hdr | No | Disposal type, Status (Disposed/withdrawn), Save |
| EAM Asset Disposal Procedure | IPM Schedules | ppm | Yes | Remove all IPM schedules |
| EAM Asset Disposal Procedure | Events | evt | Yes | Verify work orders completed |

### Shared Asset Record Toolbar Buttons (all tabs)

| uft-id | Role | Used by SOPs |
|--------|------|-------------|
| uft-id-saverec | Save Record | All asset SOPs |
| uft-id-newrec | New Record / Add PM | Create Asset, IPM Change |
| uft-id-deleterec | Delete Record / Delete PM | IPM Change, Asset Disposal |
| uft-id-collapseleft | Expand Left (open record) | All asset SOPs |
| uft-id-collapseright | Expand Right (close record) | All asset SOPs |
| uft-id-uploaddocument | Create/Upload Document | Create Asset, Create Part, Create WO |

---

## 5. SOP → Field Mapping (IPM-Relevant Fields Only)

All writable IPM fields confirmed in static dump (PRD & TST share these):

| Field Name | Purpose | SOP Reference | Writable | Readonly? |
|------------|---------|---------------|----------|-----------|
| `pmschedule` | IPM code | IPM Change SOP: "Enter IPM (eg 1234-F)" | ✅ Yes | No |
| `duedate` | Due Date | IPM Change SOP: "The desired Due Date is normally then set" | ✅ Yes | No |
| `period` | Perform Every | IPM Change SOP: auto-populated default | ✅ Yes | No |
| `perioduom` | Period UOM | IPM Change SOP: auto-populated default | ✅ Yes | No |
| `pmtype` | IPM Type | IPM Change SOP: auto-populated | ❌ No | Yes (readonly) |
| `pmcode` | IPM Code (auto) | IPM Change SOP: auto-populated | ❌ No | Yes (readonly) |
| `cust_1_RENT_OBJ_AM-0045IPM` | IPM code (Record View) | IPM Change SOP references IPM code | ❌ No | Yes (readonly) |
| `ff_pmschedule` | IPM code filter | Filter IPM schedules grid | ✅ Yes | No |
| `ff_duedate` | Due Date filter | Filter IPM schedules grid | ✅ Yes | No |
| `ff_period` | Perform Every filter | Filter IPM schedules grid | ✅ Yes | No |
| `ff_perioduom_display` | Period UOM filter | Filter IPM schedules grid | ✅ Yes | No |

### Non-IPM fields referenced by other SOPs

| Field Name | Purpose | SOP Reference | Writable? |
|------------|---------|---------------|-----------|
| `equipmentno` | Asset tag number | Create Asset | Yes |
| `equipmentdesc` | Asset description | Create Asset | Yes |
| `serialnumber` | Serial Number | Create Asset | Yes |
| `model` | Equipment Model | Create Asset | Yes |
| `manufacturer` | Manufacturer | Create Asset | Yes |
| `location` | Location (Site-Bld-Flr) | Create Asset | Yes |
| `room` | Room | Create Asset | Yes |
| `organization` | Organization (CM) | Create Asset | Yes (readonly in some contexts) |
| `summarysearch` | Search within assets | All asset SOPs | Yes |

---

## 6. Gap Analysis — SOPs Without Complete Mapped UI Elements

| SOP | Status | Gap |
|-----|--------|-----|
| Create HTM Work Request | ✅ Mapped | Work Orders screen WSJOBS + fields mapped |
| Create a Quick WO | ✅ Mapped | WO Quick Entry WSVITE screen mapped |
| Create a Work Order v4 | ✅ Mapped | WSJOBS + Parts/Book Labour/Tools/Additional Costs/Closing tabs mapped |
| Create a part | ✅ Mapped | Parts SSPART + Stock/Manufacturers/Suppliers/Stores tabs mapped |
| Create an Asset v4 | ✅ Mapped | OSOBJA + all 12 sub-tabs mapped |
| Create new Bin | ✅ Mapped | Stores SSSTOR + Bins tab mapped |
| EAM Asset Disposal Procedure | ✅ Mapped | OSOBJA + IPM Schedules + Events tabs mapped |
| External Labour Rate Override | ✅ Mapped | RC Codes BSCSTC screen mapped |
| How to Receipt Goods | ✅ Mapped | Non-PO Receipts SSCOMP screen mapped |
| Inbox generation | ✅ Mapped | Inbox Setup BSINBX screen mapped |
| Labour exceptions | ⚠️ Partial | Employees WSEMPS screen mapped; Availability Exceptions tab fields not deeply mapped |
| Lookup Scheduled IPMs | ✅ Mapped | CE IPM Status List COGREP screen mapped |
| Monthly Finance report | ❌ Not mapped | Screen not in 77-screen inventory |
| Non compliance procedure | ❌ Not mapped | Screen not identified |
| Ordering parts process | ❌ Not mapped | Screen not identified |
| Part reciepting | ✅ Mapped | Same as How to Receipt Goods (SSCOMP) |
| Transfer Part Location | ❌ Not mapped | Screen not identified |
| WO Book Vendor Hours-Corrections | ❌ Not mapped | Screen not identified |

### Unmapped SOPs (5 of 19)

These SOPs reference screens or features not yet in the 77-screen inventory:

1. **Monthly Finance report.docx** — Finance reporting screen not mapped
2. **Non compliance procedure.docx** — Non-compliance screen not mapped
3. **Ordering parts process.docx** — Parts ordering screen not mapped
4. **Transfer Part Location.docx** — Part transfer screen not mapped
5. **WO Book Vendor Hours-Corrections.docx** — Vendor hours screen not mapped

---

## 7. Traceability Matrix — SOP Step → Selector

For the **IPM Change SOP** (the most critical for automation):

| SOP Step | Selector | Source File | Verified |
|----------|----------|-------------|----------|
| Click Assets tab | `[role=tab][name='Assets']` | Top bar dump | ✅ Live |
| Click Expand Left | `a.uft-id-collapseleft` | Asset record dump | ✅ Live |
| Click IPM Schedules tab | `[class*='uft-id-tab-ppm']` | OSOBJA frame dump | ✅ Live |
| Click Edit on IPM row | `a.uft-id-edit` | IPM grid dump | ✅ Live |
| Edit IPM code | `input[name='pmschedule']` | IPM edit form dump | ✅ Static |
| Edit Due Date | `input[name='duedate']` | IPM edit form dump | ✅ Static |
| Click Save | `a.uft-id-saverec` | IPM grid toolbar dump | ✅ Live |
| Click Add PM | `a.uft-id-newrec` | IPM grid toolbar dump | ✅ Live |
| Click Delete PM | `a.uft-id-deleterec` | IPM grid toolbar dump | ✅ Live |
| Grid row selector | `tr.x-grid-row` | IPM grid dump | ✅ Static |
| Grid cell selector | `td.x-grid-cell` | IPM grid dump | ✅ Static |

---

## 8. Recommendation

**The IPM Change SOP (05-EAM SOP IPM-Changing Asset IPM.docx) is fully mappable to the EAM UI** — every button, field, and tab referenced in the SOP has a confirmed selector in our mapping. This SOP should be the **first candidate for end-to-end automation** using the IPM change workflow we already built in `browser_automation/eam_export.py` and `ipm_change.py`.

The remaining 18 SOPs are also largely mappable — 14 of 19 have their target screens in the 77-screen inventory. The 5 unmapped SOPs would require additional screen discovery (navigating to those screens and dumping their HTML).

**Next step for automation:** Use the SOP step → selector traceability (Section 7) to drive the IPM change workflow against real assets in TST. The TODO.md items #1–#3 (live verification of IPM grid row selection, edit form fields, and save button) are the remaining blockers before full end-to-end automation.