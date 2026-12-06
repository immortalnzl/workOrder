"""
EAM Locators
============
Centralised, session-stable selectors for the HxGN SmartCloud EAM app.

IMPORTANT: ExtJS component ids (``button-1133``, ``tool-1176`` ...) are
**dynamic per session**.  Never hard-code them.  Use the semantic selectors
below, which are derived from stable attributes:

* ``uft-id-*``   - UFT framework marker classes (e.g. ``uft-id-gridexportexcel``)
* ``data-qtip``  - tooltip text on buttons/tools
* ``name=``      - form field names
* ``aria-owns``  - submenu linkage
* ``uft-id-menuitem-<sfn>-<sfn>`` - menu item -> SYSTEM_FUNCTION_NAME mapping

Verified live against the running EAM session (2026-12-01).

ENVIRONMENTS
------------
The EAM host is the same for every environment; only the tenant code on the
login URL differs (TST vs PRD).  See :data:`EAM_ENVIRONMENTS` below.
"""

from urllib.parse import quote

# ============================================================
# WORK ORDERS (WSJOBS) LOCATORS - Based on actual Codegen recording
# ============================================================
WO_LOCATORS = {
    # --- Frame / navigation -----------------------------------
    # The work order list lives in a dynamically named ExtJS tab iframe.
    "list_iframe": "iframe[name^='uxtabiframe-'][name$='-frame']",
    # The frame URL carries SYSTEM_FUNCTION_NAME=WSJOBS
    "sfn": "WSJOBS",
    "work_orders_tab": "role=tab[name='Work Orders']",

    # --- Dataspy (saved search) picker ------------------------
    # The grid's search box is a uxpicktriggerfield named "summarysearch".
    "dataspy_combobox": "input[name='summarysearch']",
    "dataspy_trigger": ".x-form-dataspysearch-trigger",
    "my_work_monitor_option": "role=option[name='My Work Monitor']",

    # --- Grid toolbar ------------------------------------------
    # "Expand Right" reveals the grid toolbar (filter row + export buttons).
    # It is REQUIRED before the export button exists in the DOM.
    "expand_right_button": "a[data-qtip^='Expand Right']",
    "expand_left_button": "a[data-qtip^='Expand Left']",
    "split_view_button": "a[data-qtip^='Split View']",

    # "Save Grid To Excel" - the real export control.
    # Stable class: uft-id-gridexportexcel ; icon: exportExcel
    "export_button": "a.uft-id-gridexportexcel",
    "export_button_fallback": "a[data-qtip='Save Grid To Excel']",
    "export_button_icon": ".x-btn-icon-el.exportExcel",

    # Other grid toolbar buttons (revealed by Expand Right)
    "run_filter_button": "a[data-qtip='Run Filter']",
    "clear_filter_button": "a[data-qtip='Clear Filter']",
    "save_grid_layout_button": "a[data-qtip='Save Grid Layout']",
    "show_total_count_button": "a[data-qtip='Show Total Record Count']",

    # --- Grid rows ---------------------------------------------
    "grid_rows": "div.gsMain[role='option']",
    "grid_row_code": "div.gsItemCodeDesc",
    "grid_cell_label": "span.gsFieldLabel",
    "grid_cell_value": "span.gsFieldValue",

    # --- Record view form fields -------------------------------
    # Real field names are lowercase (verified from the live WSJOBS frame).
    "record_form": "form",
    "fields": {
        "wo": "input[name='workordernum']",
        "description": "input[name='description']",
        "equipment": "input[name='equipment']",
        "equipmentdesc": "input[name='equipmentdesc']",
        "location": "input[name='location']",
        "locationdesc": "input[name='locationdesc']",
        "workordertype": "input[name='workordertype']",
        "workorderstatus": "input[name='workorderstatus']",
        "department": "input[name='department']",
        "costcode": "input[name='costcode']",
        "assignedto": "input[name='assignedto']",
        "schedstartdate": "input[name='schedstartdate']",
        "schedenddate": "input[name='schedenddate']",
        "duedate": "input[name='duedate']",
        "datecreated": "input[name='datecreated']",
        "datecompleted": "input[name='datecompleted']",
    },

    # --- Record view tabs --------------------------------------
    "record_tabs": {
        "record_view": "role=tab[name='Record View']",
        "comments": "role=tab[name='Comments']",
        "activities": "role=tab[name='Activities']",
        "book_labour": "role=tab[name='Book Labour']",
        "book_vendor_hours": "role=tab[name='Book Vendor Hours']",
        "parts": "role=tab[name='Parts']",
        "checklist": "role=tab[name='Checklist']",
        "tools_usage": "role=tab[name='Tools Usage']",
        "additional_costs": "role=tab[name='Additional Costs']",
        "closing": "role=tab[name='Closing']",
        "documents": "role=tab[name='Documents']",
        "cost_summary": "role=tab[name='Cost Summary']",
        "elec_safe_results": "role=tab[name='Elec.Safe.Results']",
    },

    # --- Navigation ---------------------------------------------
    "next_page": "button:has-text('Next')",
    "prev_page": "button:has-text('Previous')",
    "page_info": "text=Page",
}

# ============================================================
# ASSETS (OSOBJA) LOCATORS
# ============================================================
ASSET_LOCATORS = {
    # Same dynamic tab-iframe pattern as Work Orders.
    "list_iframe": "iframe[name^='uxtabiframe-'][name$='-frame']",
    "sfn": "OSOBJA",
    "assets_tab": "role=tab[name='Assets']",

    # Grid toolbar - same pattern as WSJOBS
    "expand_right_button": "a[data-qtip^='Expand Right']",
    "export_button": "a.uft-id-gridexportexcel",
    "export_button_fallback": "a[data-qtip='Save Grid To Excel']",

    # Grid rows
    "grid_rows": "div.gsMain[role='option']",
    "grid_row_code": "div.gsItemCodeDesc",
    "grid_cell_label": "span.gsFieldLabel",
    "grid_cell_value": "span.gsFieldValue",

    # Record view form fields (real lowercase names from the live OSOBJA frame)
    "record_form": "form",
    "fields": {
        "equipmentno": "input[name='equipmentno']",
        "equipmentdesc": "input[name='equipmentdesc']",
        "assetstatus": "input[name='assetstatus']",
        "operationalstatus": "input[name='operationalstatus']",
        "ownershiptype": "input[name='ownershiptype']",
        "primaryuse": "input[name='primaryuse']",
        "category": "input[name='category']",
        "class": "input[name='class']",
        "department": "input[name='department']",
        "model": "input[name='model']",
        "serialnumber": "input[name='serialnumber']",
        "manufacturer": "input[name='manufacturer']",
        "commissiondate": "input[name='commissiondate']",
        "purchasedate": "input[name='purchasedate']",
        "location": "input[name='location']",
        "parentasset": "input[name='parentasset']",
        "yearbuilt": "input[name='yearbuilt']",
        "servicelife": "input[name='servicelife']",
    },

    # Navigation
    "next_page": "button:has-text('Next')",
    "prev_page": "button:has-text('Previous')",
    "page_info": "text=Page",
}

# ============================================================
# ASSET RECORD (OSOBJA) LOCATORS - PRD
# ============================================================
# The asset LIST page (ASSET_LOCATORS above) is only half the story.  Opening
# a single asset switches the screen into RECORD view:
#
#   Assets tab -> click a row in the asset grid -> click "Expand Left"
#   (a.uft-id-collapseleft) -> the record panel slides in.
#
# "Expand Right" (a.uft-id-collapseright) is the inverse: it collapses the
# record panel and returns to the list.  Both live in the record toolbar.
#
# The record screen is injected into the OSOBJA iframe as
# ``div#osobja-<n>`` and contains a tab strip with 12 tabs.  Each tab owns
# its OWN table - they are NOT the shared readonlygrid- panel, so every tab
# needs its own grid selector.
ASSET_RECORD_LOCATORS = {
    "sfn": "OSOBJA",
    "screen_container": "div[id^='osobja-']",

    # --- Navigation from list -> record ------------------------------
    # Click the first cell (column 0 = "Asset") of a grid row.
    "list_grid": "div[id^='readonlygrid-']",
    "list_grid_header_text": "div.x-grid-header-ct span.x-column-header-text-inner",
    "list_grid_row": "tr.x-grid-row",
    "list_grid_cell": "td.x-grid-cell",
    "list_grid_asset_column": 0,
    # Placeholder rows that are not real assets.
    "list_grid_placeholders": ["-NOT APPLICABLE", "-UNKNOWN", "Not an Asset",
                               "Asset number Unknown"],

    # "Expand Left" opens the record panel; "Expand Right" closes it.
    "expand_left_button": "a.uft-id-collapseleft",
    "expand_right_button": "a.uft-id-collapseright",

    # --- Record header -----------------------------------------------
    "record_title": ".pagetitle",
    "record_code": ".recordcode",
    "record_desc": ".recorddesc",

    # --- Record tabs --------------------------------------------------
    # Tab anchors carry a stable uft-id-tab-<code> class.
    "tab": "[role=tab][class*='uft-id-tab-']",
    "tab_code_prefix": "uft-id-tab-",
    "tabs": {
        "record_view": "Record View",
        "comments": "Comments",
        "events": "Events",
        "ipm_schedules": "IPM Schedules",
        "parts_associated": "Parts Associated",
        "costs": "Costs",
        "warranties": "Warranties",
        "material_usage": "Material Usage",
        "structure": "Structure",
        "documents": "Documents",
        "experience": "Experience",
        "elec_safe_results": "Elec.Safe.Results",
    },
    # Tab code -> (label, table kind).  "grid" = standard ExtJS grid,
    # "tree" = treegrid panel, "report" = external Cognos iframe.
    "tab_kinds": {
        "cmt": ("Comments", "empty"),
        "evt": ("Events", "grid"),
        "ppm": ("IPM Schedules", "grid"),
        "pas": ("Parts Associated", "grid"),
        "cst": ("Costs", "grid"),
        "wty": ("Warranties", "grid"),
        "matl": ("Material Usage", "grid"),
        "stc": ("Structure", "tree"),
        "doc": ("Documents", "tree"),
        "ut1": ("Experience", "report"),
        "xer": ("Elec.Safe.Results", "grid"),
    },

    # --- IPM Schedules (ppm) tab grid ------------------------------------
    # The IPM Schedules tab renders its own grid once activated.  Rows carry
    # the IPM code in the first column ("IPM").  Edit/Add PM/Submit live on
    # the grid toolbar (uft-id-edit / uft-id-newrec / uft-id-savere).
    "ipm_tab": "[class*='uft-id-tab-ppm']",
    "ipm_grid": "div[id^='readonlygrid-']",
    "ipm_add_button": "a.uft-id-newrec",
    "ipm_delete_button": "a.uft-id-delete",
    "ipm_clear_button": "a.uft-id-clearr",
    # IPM record-view fields (verified live on the OSOBJA Record View tab).
    "ipm_last_wo_field": "input[name='dateoflastwo']",

    # --- Generic table selectors (each tab renders its own) -----------
    "grid": "div.x-grid",
    "grid_panel": "div[id^='readonlygrid-'], div[id^='treepanel-']",
    "grid_header_text": "div.x-grid-header-ct span.x-column-header-text-inner",
    "grid_row": "tr.x-grid-row",
    "grid_row_div": "div.x-grid-row",
    "grid_cell": "td.x-grid-cell",
    "grid_cell_div": "div.x-grid-cell",
    "grid_empty": "div.x-grid-empty",
    "tree_panel": "div[id^='treepanel-']",

    # Experience tab is a Cognos report in a nested iframe.
    "report_iframe": "iframe[src*='runtabreport']",
    "report_iframe_src_contains": "runtabreport",

    # --- Record View fields (42 visible on PRD) ----------------------
    # name -> (label, readonly)
    "record_fields": {
        "organization": ("Organization", True),
        "equipmentno": ("", True),
        "equipmentdesc": ("", True),
        "assetstatus": ("Status", False),
        "cust_1_CHAR_OBJ_EQ-0045UM": ("Maintenance Status", True),
        "udfchar12": ("Requested Status", False),
        "ownershiptype": ("Ownership Type", False),
        "udfchar01": ("Custom Description", False),
        "category": ("Equipment Model", False),
        "class": ("Description Code", False),
        "department": ("Service Contact", False),
        "purchasingassetid": ("Finance Asset ID", False),
        "oemsitesystemid": ("OEM Site/System ID", False),
        "alias": ("EndUser Equip Alias ID", False),
        "serialnumber": ("Serial Number", False),
        "udfchar06": ("Firmware Revision", False),
        "model": ("Manuf Model Ref", False),
        "costcode": ("RC Code", False),
        "cust_1_RENT_OBJ_AM-0045CAT1": ("Category of Asset", False),
        "cust_1_RENT_OBJ_AM-0045ECT1": ("Elect. Class/Type", False),
        "safety": ("Safety Comments", False),
        "cust_1_NUM_OBJ_EQ-0045REPYR": ("Replace Year Estim.", True),
        "commissiondate": ("Commission Date", False),
        "equipmentvalue": ("Purchase Price", False),
        "purchaseorder": ("Purchase Order #", False),
        "udfnum01": ("FAR (FPIM) Price", True),
        "udfnum02": ("FAR (FPIM) NBV", True),
        "manufacturer": ("Manufacturer", False),
        "udfchar03": ("Supplier", False),
        "udfchar02": ("Agent", False),
        "cust_1_DATE_OBJ_AM-0045EOL": ("End of Manufacture", False),
        "cust_1_DATE_OBJ_AM-0045EOS": ("End of Support", False),
        "parentasset": ("Parent Asset", False),
        "costrollupparentasset": ("Cost Roll-up", False),
        "location": ("Location (Site-Bld-Flr)", False),
        "udfchar05": ("Room", False),
        "phonenumber": ("Phone Number", False),
        "cust_1_CHAR_OBJ_EQ-0045CONT": ("External Contract Ref", False),
        "cust_1_RENT_OBJ_EQ-0045BATMA": ("Main Battery Part#", False),
        "cust_1_CHAR_OBJ_EQ-0045BATTY": ("Battery Type/Capacity", False),
        "cust_1_NUM_OBJ_EQ-0045BATEN": ("Batt. Endurance (hrs)", False),
        "cust_1_DATE_OBJ_EQ-0045BATRE": ("Last Battery Replace", False),
    },

    # --- Grid columns per tab ----------------------------------------
    "grid_columns": {
        "evt": ["Event", "Organization", "Event Type", "Equipment",
                "Description", "Type", "Service Contact", "Status",
                "Assigned To", "Sched. Start Date", "Date Completed"],
        "ppm": ["IPM", "Custom IPM Description", "Description",
                "Work Order Org.", "Service Contact", "Location",
                "Location Org.", "Perform Every", "Period UOM", "Due Date",
                "Work Order", "Updated", "IPM Type", "WO IPM Class",
                "RC Code", "Assigned To", "Date Deactivated",
                "Date of Last WO", "Set ID"],
        "pas": ["CE Part", "Description", "Part Org.", "Quantity", "UOM",
                "From Model", "Component Location"],
        "cst": ["Work Order", "Type", "Organization", "Currency",
                "Material Cost", "Labour Cost", "Tool Cost", "Total Cost",
                "Hours Worked", "Status", "Sched. End Date", "Description"],
        "wty": ["Warranty", "Description", "Coverage Type", "Start Date",
                "Expiration Date", "Active", "Duration", "Duration UOM",
                "Threshold", "Threshold UOM", "UOM"],
        "matl": ["Date", "CE Part", "Description", "Quantity", "Price",
                 "Work Order", "Last Value", "Meter Unit", "WO Type"],
        "stc": ["Type", "Code", "Organization"],
        "xer": ["EST Performed By", "EST Date/Time", "EST Serial #",
                "EST Asset #", "Elect Class/Type", "Test Sequence ID",
                "Organization", "Equipment ID", "WO Number", "Pass/Fail",
                "Comments", "Earth Bond", "Insulation Resistance",
                "Insulation to Enclosure", "Insulation to APs",
                "EST Line/Load", "Earth Leakage", "Earth Leakage-NO",
                "Applied Part Leakage", "App.Part Leakage-NO",
                "App.Part Leakage-EO", "Mains Contact", "Enclosure Leakage",
                "Enclosure Leaka-NO", "Enclosure Leak-EO", "Lead/Cord Test",
                "Spare 1", "Spare 2", "WO Update Status", "WO Updated Date",
                "Record ID"],
    },

    # --- Filter fields per tab ---------------------------------------
    # Every grid tab exposes the same filter-row pattern: a dataspy, a
    # filter field list, and one ff_<column> input per grid column.
    "filter_fields": {
        "evt": ["ff_eventno", "ff_organization", "ff_eventtype",
                "ff_equipment", "ff_description", "ff_wotype",
                "ff_department", "ff_statusdisplay", "ff_assignedto",
                "ff_schedstartdate", "ff_completiondate"],
        "ppm": ["ff_pmschedule", "ff_udfchar31", "ff_description", "ff_woorg",
                "ff_department", "ff_location", "ff_locationorg", "ff_period",
                "ff_perioduom_display", "ff_duedate", "ff_workorder",
                "ff_pmtype_display", "ff_class", "ff_costcode",
                "ff_assignedto", "ff_datedeactivated", "ff_dateoflastwo",
                "ff_setid"],
        "pas": ["ff_papartcode", "ff_description", "ff_partorg", "ff_quantity",
                "ff_partuom", "ff_partlocation"],
        "cst": ["ff_workorder", "ff_jobtypedesc", "ff_organization",
                "ff_currency", "ff_matcost", "ff_laborcost", "ff_toolcost",
                "ff_totalcost", "ff_hrsworked", "ff_statusdisplay",
                "ff_schedenddate", "ff_workorderdescription"],
        "wty": ["ff_warrantycode", "ff_warrantydesc", "ff_coveragetype_display",
                "ff_warstart", "ff_warexpire", "ff_duration", "ff_durationuom",
                "ff_threshold", "ff_thresholduom", "ff_meterunit"],
        "matl": ["ff_datevalue", "ff_partcode", "ff_partdescription", "ff_qty",
                 "ff_price", "ff_workorder", "ff_lastvalue", "ff_meterunit",
                 "ff_wotype_desc"],
        "stc": ["ff_objutype", "ff_code", "ff_organization"],
        "xer": ["ff_est_010", "ff_est_020", "ff_est_030", "ff_est_040",
                "ff_est_050", "ff_est_060", "ff_est_070", "ff_est_080",
                "ff_est_090", "ff_est_100", "ff_est_110a", "ff_est_200",
                "ff_est_210", "ff_est_220", "ff_est_230", "ff_est_240",
                "ff_est_250", "ff_est_260", "ff_est_270", "ff_est_280",
                "ff_est_290", "ff_est_300", "ff_est_310", "ff_est_320",
                "ff_est_330", "ff_est_340", "ff_est_350", "ff_est_360",
                "ff_est_400", "ff_est_410", "ff_est_pk"],
    },
    # Shared filter controls present on every grid tab.
    "common_filter_fields": ["dataspylist", "filterfields",
                             "selfiltervaluectrl", "showfilter"],

    # --- IPM Schedules (ppm tab) edit controls --------------------------
    # Verified live against TST (2026-12-06).  Clicking the IPM Schedules tab
    # (uft-id-tab-ppm) renders a grid of IPM schedule rows.  Each row has an
    # inline Edit button; clicking it opens editable fields for that row.
    "ipm_edit_button": "a.uft-id-edit",
    "ipm_save_button": "a.uft-id-saverec",
    "ipm_add_button": "a.uft-id-newrec",
    "ipm_delete_button": "a.uft-id-deleterec",
    "ipm_run_filter_button": "a.uft-id-runfilter",
    "ipm_clear_filter_button": "a.uft-id-clearfilter",
    "ipm_export_button": "a.uft-id-gridexportexcel",
    # IPM schedule edit form fields (writable, inside the ppm tab grid):
    "ipm_code_field": "input[name='pmschedule']",
    "ipm_date_field": "input[name='duedate']",
    "ipm_period_field": "input[name='period']",
    "ipm_period_uom_field": "input[name='perioduom']",
    # IPM grid filter row fields (writable):
    "ipm_filter_code_field": "input[name='ff_pmschedule']",
    "ipm_filter_date_field": "input[name='ff_duedate']",
    "ipm_filter_period_field": "input[name='ff_period']",
    "ipm_filter_period_uom_field": "input[name='ff_perioduom_display']",
    "ipm_filter_pm_type_field": "input[name='ff_pmtype_display']",
    # Row / cell selectors for the IPM grid (each tab owns its own grid).
    "ipm_grid_row": "div[id^='readonlygrid-'] tr.x-grid-row",
    "ipm_grid_cell": "td.x-grid-cell",
    # Tab code for IPM Schedules within an asset record.
    "ipm_tab_code": "ppm",

    # --- Equipment / Asset tabs -----------------------------------------
    # There is NO separate Equipment or Asset tab inside an asset record.
    # All asset header fields (equipment number, description, serial, model,
    # manufacturer, location, dates, etc.) live on the Record View tab
    # (uft-id-tab-hdr).  The Record View tab also carries the IPM code field
    # cust_1_RENT_OBJ_AM-0045IPM (readonly).
    "record_view_tab_code": "hdr",
    "ipm_code_record_view_field": "input[name='cust_1_RENT_OBJ_AM-0045IPM']",
}

# ============================================================
# ARCHIVED EVENTS (WSJOBA) LOCATORS - PRD ONLY
# ============================================================
# PRD-only page under Work > Setup.  Unlike WSJOBS/OSOBJA it does NOT
# live in a tab iframe: the content is injected into the MAIN shell as
# ``div#wsjoba-<n>`` (class ``uft-screen``) and the backing request URL
# is ``/web/base/WSJOBA?USER_FUNCTION_NAME=WSJOBA&FUNCTION_CLASS=WEBL``
# with no SYSTEM_FUNCTION_NAME query parameter.
#
# The grid renders as a standard ExtJS grid (not the gsMain summary
# view), so its columns come from the grid header row.
ARCHIVED_EVENTS_LOCATORS = {
    "sfn": "WSJOBA",
    "menu_path": "Work > Setup > Archived Events",
    "menu_class": "uft-id-menuitem-wsjoba-wsjoba",
    "tab_name": "Archived Events",

    # The screen container is injected into the main shell document.
    "screen_container": "div[id^='wsjoba-'][class*='uft-screen']",
    "screen_container_prefix": "wsjoba-",

    # Grid toolbar - same pattern as the other list screens.
    "expand_right_button": "a[data-qtip^='Expand Right']",
    "export_button": "a.uft-id-gridexportexcel",
    "export_button_fallback": "a[data-qtip='Save Grid To Excel']",

    # Grid header cells carry the column labels.  The label text lives in
    # ``span.x-column-header-text-inner`` inside the header container
    # (``div.x-grid-header-ct``); the grid itself is ``div[id^='readonlygrid-']``.
    "grid": "div[id^='readonlygrid-']",
    "grid_header_container": "div.x-grid-header-ct",
    "grid_header_text": "span.x-column-header-text-inner",
    "grid_cell": "td.x-grid-cell",

    # Filter / dataspy controls (names verified live on PRD).
    "fields": {
        "esearch": "input[name='esearch']",
        "dataspylist": "input[name='dataspylist']",
        "filterfields": "input[name='filterfields']",
        "selfiltervaluectrl": "input[name='selfiltervaluectrl']",
        "showfilter": "input[name='showfilter']",
        "organization": "input[name='ff_organization']",
        "department": "input[name='ff_department']",
        "workordernum": "input[name='ff_workordernum']",
        "datecreated": "input[name='ff_datecreated']",
        "udfdate03": "input[name='ff_udfdate03']",
        "equipment": "input[name='ff_equipment']",
        "udfchar12": "input[name='ff_udfchar12']",
        "description": "input[name='ff_description']",
        "workorderstatus": "input[name='ff_workorderstatus_display']",
        "woclass": "input[name='ff_woclass']",
        "reportedby": "input[name='ff_reportedby']",
        "schedstartdate": "input[name='ff_schedstartdate']",
        "costcode": "input[name='ff_costcode']",
        "rejectreason": "input[name='ff_rejectreason']",
        "location": "input[name='ff_location']",
        "locationorg": "input[name='ff_locationorg']",
        "pmcode": "input[name='ff_pmcode']",
        "udfchar13": "input[name='ff_udfchar13']",
        "customer": "input[name='ff_customer']",
    },

    # Grid columns (verified live on PRD, 2026-12-01).
    "grid_columns": [
        "Organization",
        "Service Contact",
        "Work Order",
        "Date Created",
        "Date Closed",
        "Equipment",
        "Equip Custom Descript",
        "Description",
        "Status",
        "WO IPM Class",
        "Reported By",
        "Sched. Start Date",
        "RC Code",
        "Reject Reason",
        "Location",
        "Location Org.",
        "IPM Schedule",
        "Elect. Class/Type",
        "Customer",
    ],
}

# ============================================================
# COMMON LOCATORS (SSO, Navigation)
# ============================================================
COMMON_LOCATORS = {
    # --- SSO Login - Microsoft Entra ID -------------------------
    "sso_username": "input[name='loginfmt']",
    "sso_password": "input[name='passwd']",
    "sso_signin": "input[type='submit'][value='Sign in']",
    "sso_next": "input[type='submit'][value='Next']",
    "sso_stay_signed_in": "input[id='idSIButton9']",  # "Yes" button

    # --- EAM URLs ----------------------------------------------
    "eam_base_url": "https://se2.eam.hxgnsmartcloud.com",
    "eam_sso_url": "https://se2.eam.hxgnsmartcloud.com/sso/samlconnect?service=https%3A%2F%2Fse2.eam.hxgnsmartcloud.com%3A443%2Fweb%2Fbase%2Fssoservlet%3Ftenant%3DQVMKX1703101517_TST",
    "eam_login_url": "https://se2.eam.hxgnsmartcloud.com/web/base/logindisp?tenant=QVMKX1703101517_TST",
    "eam_common_url": "https://se2.eam.hxgnsmartcloud.com/web/base/COMMON",

    # --- Top-level tabs ----------------------------------------
    "work_orders_tab": "role=tab[name='Work Orders']",
    "assets_tab": "role=tab[name='Assets']",
    "main_menu": "div[role='navigation']",

    # --- Main menu buttons (Work / Materials / Equipment / ...) --
    # These are the six top-level menus in the EAM header.
    # NOTE: PRD additionally exposes a "Vehicles" menu (see
    # :data:`ENVIRONMENT_DIFFS`).  The ExtJS ids are session-dynamic, so
    # resolve these by their visible inner text at runtime rather than by
    # the numeric id.
    "menu_buttons": {
        "Work": "a.x-btn:has-text('Work')",
        "Materials": "a.x-btn:has-text('Materials')",
        "Equipment": "a.x-btn:has-text('Equipment')",
        "Purchasing": "a.x-btn:has-text('Purchasing')",
        "Operations": "a.x-btn:has-text('Operations')",
        "Administration": "a.x-btn:has-text('Administration')",
    },

    # --- Menu item structure -----------------------------------
    # Container: div.x-menu[id="menu-NNNN"]
    # Item:      div.x-menu-item[id="menuitem-NNNN"] > a.x-menu-item-link
    # Submenu:   parent <a> carries aria-owns="menu-NNNN"
    # SFN:       class uft-id-menuitem-<sfn>-<sfn> on the div.x-menu-item
    "menu_container": "div.x-menu",
    "menu_item": "div.x-menu-item",
    "menu_item_link": "a.x-menu-item-link",
    "menu_item_text": "span.x-menu-item-text",
    "menu_item_sfn_class": "uft-id-menuitem-",
}

# ============================================================
# ENVIRONMENTS (TST / PRD)
# ============================================================
# The EAM host is identical for both environments - only the tenant code
# appended to the login URL differs:
#
#   TST -> https://se2.eam.hxgnsmartcloud.com/web/base/logindisp?tenant=QVMKX1703101517_TST
#   PRD -> https://se2.eam.hxgnsmartcloud.com/web/base/logindisp?tenant=QVMKX1703101517_PRD
#
# The tenant code is overridable at runtime (CLI ``--tenant``, the export
# server's ``tenant`` parameter, or the monitor's tenant field) because a
# site may have been provisioned with a different code than the default.
EAM_ENVIRONMENTS = {
    "TST": {
        "label": "Test",
        "tenant": "QVMKX1703101517_TST",
    },
    "PRD": {
        "label": "Production",
        "tenant": "QVMKX1703101517_PRD",
    },
}

DEFAULT_ENVIRONMENT = "TST"


def get_environment_config(environment=None, tenant=None, base_url=None):
    """Resolve the URLs for an EAM environment.

    Returns a dict with ``environment``, ``label``, ``base_url``, ``tenant``,
    ``login_url``, ``sso_url`` and ``common_url``.
    """
    env_key = str(environment or DEFAULT_ENVIRONMENT).strip().upper()
    cfg = EAM_ENVIRONMENTS.get(env_key)
    if cfg is None:
        raise ValueError(
            f"Unknown EAM environment {environment!r}. "
            f"Valid options: {', '.join(sorted(EAM_ENVIRONMENTS))}"
        )

    base = str(base_url or COMMON_LOCATORS["eam_base_url"]).rstrip('/')
    tenant_code = str(tenant or cfg["tenant"]).strip()
    if not tenant_code:
        raise ValueError(f"No tenant code supplied for environment {env_key}")

    login_url = f"{base}/web/base/logindisp?tenant={tenant_code}"
    sso_url = (
        f"{base}/sso/samlconnect?service="
        + quote(f"{base}:443/web/base/ssoservlet?tenant={tenant_code}", safe="")
    )
    common_url = f"{base}/web/base/COMMON"

    return {
        "environment": env_key,
        "label": cfg["label"],
        "base_url": base,
        "tenant": tenant_code,
        "login_url": login_url,
        "sso_url": sso_url,
        "common_url": common_url,
    }


# ============================================================
# SYSTEM_FUNCTION_NAME (SFN) MAP
# ============================================================
# Leaf pages discovered by the recursive Scrapling menu mapper.
# Key = human readable menu path, value = SYSTEM_FUNCTION_NAME.
# Full tree (6 menus, 43 top-level items, ~200 leaves) is available in
# /tmp/eam_tree.json - regenerate with the Scrapling mapper if needed.
SFN_MAP = {
    # Work
    "Work > Work Orders": "WSJOBS",
    "Work > Setup > Employees": "WSEMPS",
    "Work > Setup > Qualifications": "WSQUAL",
    "Work > Setup > Shifts": "WSSHIF",
    "Work > Setup > Supervisors": "WSSUPR",
    "Work > Setup > Tools": "WSTOOL",
    "Work > Reports > Print Work Order": "WZJOBF",
    "Work > Reports > WO Backlog Report": "WZBLOG",
    # Equipment
    "Equipment > Assets": "OSOBJA",
    # Purchasing
    "Purchasing > Purchase Orders": "PSPORD",
    "Purchasing > PO Receipts": "SSRECV",
    # Materials
    "Materials > Parts": "SSPART",
    # PRD only (see ENVIRONMENT_DIFFS)
    "Work > Setup > Archived Events": "WSJOBA",
}

# ============================================================
# ENVIRONMENT DIFFERENCES (PRD vs TST)
# ============================================================
# PRD and TST share the same EAM host and the same application code; only
# the tenant differs.  A full side-by-side mapping (menu tree + page DOM +
# exported XLSX headers) was run against both tenants on 2026-12-01 and
# produced exactly the differences listed below.  Everything else is
# identical, so the shared locators above apply to both environments.
#
#   * Menu tree: 242 PRD leaves vs 241 TST leaves -> 1 PRD-only page.
#   * Page DOM:  WSJOBS / OSOBJA / SSRECV / SSPART / PSPORD all match
#     except for one extra asset field (see ``asset_fields`` below).
#   * Exports:   raw XLSX headers are byte-for-byte identical (20 work
#     order columns, 17 asset columns in both environments).
ENVIRONMENT_DIFFS = {
    "PRD": {
        # --- PRD-only menu pages ---------------------------------
        "pages": {
            "Work > Setup > Archived Events": {
                "sfn": "WSJOBA",
                "menu_class": "uft-id-menuitem-wsjoba-wsjoba",
                # The page renders into the MAIN shell (div#wsjoba-NNNN,
                # class "uft-screen") rather than into a tab iframe, and
                # its request URL carries no SYSTEM_FUNCTION_NAME query
                # param - so get_frame_by_sfn() cannot resolve it.
                "container_prefix": "wsjoba-",
                "container_class": "uft-screen",
                "tab_name": "Archived Events",
            },
        },

        # --- PRD-only form fields --------------------------------
        # Extra unlabelled text input on the Assets (OSOBJA) record form.
        "asset_fields": {
            "udfchar26": "input[name='udfchar26']",
        },

        # --- PRD-only top-level menus ----------------------------
        # "Vehicles" is irrelevant to the work-order export pipeline and
        # is intentionally not mapped further.
        "menu_buttons": ["Vehicles"],
    },
    "TST": {
        "pages": {},
        "asset_fields": {},
        "menu_buttons": [],
    },
}


def get_environment_diffs(environment=None):
    """Return the PRD/TST difference map for an environment.

    Returns a dict with ``pages``, ``asset_fields`` and ``menu_buttons``
    keys.  Unknown environments fall back to an empty diff set.
    """
    env_key = str(environment or DEFAULT_ENVIRONMENT).strip().upper()
    return ENVIRONMENT_DIFFS.get(
        env_key, {"pages": {}, "asset_fields": {}, "menu_buttons": []}
    )