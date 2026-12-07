"""
EAM Locators - Base Classes
===========================
Centralised, session-stable selectors for the HxGN SmartCloud EAM app.

This module provides base locator classes that eliminate triplication across
WO_LOCATORS, ASSET_LOCATORS, and ASSET_RECORD_LOCATORS.

IMPORTANT: ExtJS component ids (``button-1133``, ``tool-1176`` ...) are
**dynamic per session**.  Never hard-code them.  Use the semantic selectors
below, which are derived from stable attributes:
* ``uft-id-*``   - UFT framework marker classes (e.g. ``uft-id-gridexportexcel``)
* ``data-qtip``  - tooltip text on buttons/tools
* ``name=``      - form field names
* ``aria-owns``  - submenu linkage
* ``uft-id-menuitem-<sfn>-<sfn>`` - menu item -> SYSTEM_FUNCTION_NAME mapping

Verified live against the running EAM session (2026-12-01).
"""

from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field


# ============================================================
# BASE LOCATOR CLASSES
# ============================================================

@dataclass
class BaseLocators:
    """Base class containing common iframe, grid, button patterns shared across EAM screens."""

    # --- Frame / navigation ---
    # The list pages live in dynamically named ExtJS tab iframes
    list_iframe: str = "iframe[name^='uxtabiframe-'][name$='-frame']"

    # --- Grid toolbar (common pattern across WSJOBS, OSOBJA, etc.) ---
    expand_right_button: str = "a[data-qtip^='Expand Right']"
    expand_left_button: str = "a[data-qtip^='Expand Left']"
    split_view_button: str = "a[data-qtip^='Split View']"

    # "Save Grid To Excel" - the real export control
    # Stable class: uft-id-gridexportexcel ; icon: exportExcel
    export_button: str = "a.uft-id-gridexportexcel"
    export_button_fallback: str = "a[data-qtip='Save Grid To Excel']"
    export_button_icon: str = ".x-btn-icon-el.exportExcel"

    # Other grid toolbar buttons (revealed by Expand Right)
    run_filter_button: str = "a[data-qtip='Run Filter']"
    clear_filter_button: str = "a[data-qtip='Clear Filter']"
    save_grid_layout_button: str = "a[data-qtip='Save Grid Layout']"
    show_total_count_button: str = "a[data-qtip='Show Total Record Count']"

    # --- Grid selectors (shared across all list screens) ---
    # Grid rows in the summary/gsMain view
    grid_rows: str = "div.gsMain[role='option']"
    grid_row_code: str = "div.gsItemCodeDesc"
    grid_cell_label: str = "span.gsFieldLabel"
    grid_cell_value: str = "span.gsFieldValue"

    # --- Standard ExtJS grid selectors (used by record tabs) ---
    grid: str = "div.x-grid"
    grid_panel: str = "div[id^='readonlygrid-'], div[id^='treepanel-']"
    grid_header_text: str = "div.x-grid-header-ct span.x-column-header-text-inner"
    grid_row: str = "tr.x-grid-row"
    grid_row_div: str = "div.x-grid-row"
    grid_cell: str = "td.x-grid-cell"
    grid_cell_div: str = "div.x-grid-cell"
    grid_empty: str = "div.x-grid-empty"
    tree_panel: str = "div[id^='treepanel-']"

    # --- Navigation / pagination ---
    next_page: str = "button:has-text('Next')"
    prev_page: str = "button:has-text('Previous')"
    page_info: str = "text=Page"

    # --- Record form ---
    record_form: str = "form"

    # --- Common filter controls (present on every grid tab) ---
    common_filter_fields: List[str] = field(default_factory=lambda: [
        "dataspylist", "filterfields", "selfiltervaluectrl", "showfilter"
    ])

    def get_grid_selectors(self) -> Dict[str, str]:
        """Return dict of shared grid selectors for backwards compatibility."""
        return {
            "grid": self.grid,
            "grid_panel": self.grid_panel,
            "grid_header_text": self.grid_header_text,
            "grid_row": self.grid_row,
            "grid_row_div": self.grid_row_div,
            "grid_cell": self.grid_cell,
            "grid_cell_div": self.grid_cell_div,
            "grid_empty": self.grid_empty,
            "tree_panel": self.tree_panel,
        }

    def get_grid_toolbar_selectors(self) -> Dict[str, str]:
        """Return dict of shared grid toolbar selectors."""
        return {
            "expand_right_button": self.expand_right_button,
            "expand_left_button": self.expand_left_button,
            "split_view_button": self.split_view_button,
            "export_button": self.export_button,
            "export_button_fallback": self.export_button_fallback,
            "export_button_icon": self.export_button_icon,
            "run_filter_button": self.run_filter_button,
            "clear_filter_button": self.clear_filter_button,
            "save_grid_layout_button": self.save_grid_layout_button,
            "show_total_count_button": self.show_total_count_button,
        }

    def get_navigation_selectors(self) -> Dict[str, str]:
        """Return dict of shared navigation selectors."""
        return {
            "next_page": self.next_page,
            "prev_page": self.prev_page,
            "page_info": self.page_info,
        }

    def get_list_iframe_selector(self) -> str:
        """Return the list iframe selector."""
        return self.list_iframe


@dataclass
class WorkOrderLocators(BaseLocators):
    """Work Order (WSJOBS) specific locators."""

    sfn: str = "WSJOBS"
    work_orders_tab: str = "role=tab[name='Work Orders']"

    # --- Dataspy (saved search) picker ---
    dataspy_combobox: str = "input[name='summarysearch']"
    dataspy_trigger: str = ".x-form-dataspysearch-trigger"
    my_work_monitor_option: str = "role=option[name='My Work Monitor']"

    # --- Record view form fields ---
    # Real field names are lowercase (verified from the live WSJOBS frame)
    fields: Dict[str, str] = field(default_factory=lambda: {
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
    })

    # --- Record view tabs ---
    record_tabs: Dict[str, str] = field(default_factory=lambda: {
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
    })


@dataclass
class AssetLocators(BaseLocators):
    """Asset (OSOBJA) list page locators."""

    sfn: str = "OSOBJA"
    assets_tab: str = "role=tab[name='Assets']"

    # --- Record view form fields (real lowercase names from the live OSOBJA frame) ---
    fields: Dict[str, str] = field(default_factory=lambda: {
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
    })


@dataclass
class AssetRecordLocators(BaseLocators):
    """Asset Record (OSOBJA) detail view locators - tabs inside an opened asset record."""

    sfn: str = "OSOBJA"
    screen_container: str = "div[id^='osobja-']"

    # --- Navigation from list -> record ---
    list_grid: str = "div[id^='readonlygrid-']"
    list_grid_header_text: str = "div.x-grid-header-ct span.x-column-header-text-inner"
    list_grid_row: str = "tr.x-grid-row"
    list_grid_cell: str = "td.x-grid-cell"
    list_grid_asset_column: int = 0
    list_grid_placeholders: List[str] = field(default_factory=lambda: [
        "-NOT APPLICABLE", "-UNKNOWN", "Not an Asset", "Asset number Unknown"
    ])
    # Search/filter field in the asset list grid toolbar
    # ExtJS textfield for filtering the grid (stable selector via name attribute or placeholder)
    list_grid_search_field: str = "input[name='ff_equipment'], input[name='esearch'], input[id^='textfield-'][placeholder*='Search'], input[id^='textfield-'][placeholder*='Filter']"

    # "Expand Left" opens the record panel; "Expand Right" closes it.
    # Note: These override the base class to use uft-id- specific selectors
    expand_left_button: str = "a.uft-id-collapseleft"
    expand_right_button: str = "a.uft-id-collapseright"

    # --- Record header ---
    record_title: str = ".pagetitle"
    record_code: str = ".recordcode"
    record_desc: str = ".recorddesc"

    # --- Record tabs ---
    tab: str = "[role=tab][class*='uft-id-tab-']"
    tab_code_prefix: str = "uft-id-tab-"
    tabs: Dict[str, str] = field(default_factory=lambda: {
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
    })

    # Tab code -> (label, table kind). "grid" = standard ExtJS grid,
    # "tree" = treegrid panel, "report" = external Cognos iframe.
    tab_kinds: Dict[str, tuple] = field(default_factory=lambda: {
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
    })

    # --- IPM Schedules (ppm) tab ---
    ipm_tab: str = "[class*='uft-id-tab-ppm']"
    ipm_add_button: str = "a.uft-id-newrec"
    ipm_delete_button: str = "a.uft-id-delete"
    ipm_clear_button: str = "a.uft-id-clearr"
    ipm_edit_button: str = "a.uft-id-edit"
    # uft-id-savere is the IPM grid Submit button (confirmed live);
    # uft-id-saverec is the Record Save button for the entire record.
    ipm_save_button: str = "a.uft-id-savere"
    ipm_cancel_button: str = "a.uft-id-cancelrec"
    ipm_run_filter_button: str = "a.uft-id-runfilter"
    ipm_clear_filter_button: str = "a.uft-id-clearfilter"
    ipm_export_button: str = "a.uft-id-gridexportexcel"
    ipm_last_wo_field: str = "input[name='dateoflastwo']"

    # IPM record-view fields (verified live on the OSOBJA Record View tab)
    ipm_code_field: str = "input[name='pmschedule']"
    ipm_date_field: str = "input[name='duedate']"
    ipm_period_field: str = "input[name='period']"
    ipm_period_uom_field: str = "input[name='perioduom']"

    # IPM grid filter row fields (writable):
    ipm_filter_code_field: str = "input[name='ff_pmschedule']"
    ipm_filter_date_field: str = "input[name='ff_duedate']"
    ipm_filter_period_field: str = "input[name='ff_period']"
    ipm_filter_period_uom_field: str = "input[name='ff_perioduom_display']"
    ipm_filter_pm_type_field: str = "input[name='ff_pmtype_display']"

    # Row / cell selectors for the IPM grid (each tab owns its own grid)
    ipm_grid_row: str = "div[id^='readonlygrid-'] tr.x-grid-row"
    ipm_grid_cell: str = "td.x-grid-cell"

    # Tab code for IPM Schedules within an asset record
    ipm_tab_code: str = "ppm"

    # --- Record View fields (42 visible on PRD) ---
    # name -> (label, readonly)
    record_fields: Dict[str, tuple] = field(default_factory=lambda: {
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
    })

    # --- Grid columns per tab ---
    grid_columns: Dict[str, List[str]] = field(default_factory=lambda: {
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
    })

    # --- Filter fields per tab ---
    filter_fields: Dict[str, List[str]] = field(default_factory=lambda: {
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
    })

    # --- Equipment / Asset tabs ---
    record_view_tab_code: str = "hdr"
    ipm_code_record_view_field: str = "input[name='cust_1_RENT_OBJ_AM-0045IPM']"


# ============================================================
# COMPOSITE LOCATORS FOR BACKWARDS COMPATIBILITY
# ============================================================

# Create instances for backwards compatibility
WO_LOCATORS_INSTANCE = WorkOrderLocators()
ASSET_LOCATORS_INSTANCE = AssetLocators()
ASSET_RECORD_LOCATORS_INSTANCE = AssetRecordLocators()

# Build dict representations for backwards compatibility
def _wo_to_dict() -> Dict[str, Any]:
    """Convert WorkOrderLocators to dict for backwards compatibility."""
    base = WO_LOCATORS_INSTANCE
    return {
        "list_iframe": base.list_iframe,
        "sfn": base.sfn,
        "work_orders_tab": base.work_orders_tab,
        "dataspy_combobox": base.dataspy_combobox,
        "dataspy_trigger": base.dataspy_trigger,
        "my_work_monitor_option": base.my_work_monitor_option,
        **base.get_grid_toolbar_selectors(),
        "grid_rows": base.grid_rows,
        "grid_row_code": base.grid_row_code,
        "grid_cell_label": base.grid_cell_label,
        "grid_cell_value": base.grid_cell_value,
        "record_form": base.record_form,
        "fields": base.fields,
        "record_tabs": base.record_tabs,
        **base.get_navigation_selectors(),
    }

def _asset_to_dict() -> Dict[str, Any]:
    """Convert AssetLocators to dict for backwards compatibility."""
    base = ASSET_LOCATORS_INSTANCE
    return {
        "list_iframe": base.list_iframe,
        "sfn": base.sfn,
        "assets_tab": base.assets_tab,
        **base.get_grid_toolbar_selectors(),
        "grid_rows": base.grid_rows,
        "grid_row_code": base.grid_row_code,
        "grid_cell_label": base.grid_cell_label,
        "grid_cell_value": base.grid_cell_value,
        "record_form": base.record_form,
        "fields": base.fields,
        **base.get_navigation_selectors(),
    }

def _asset_record_to_dict() -> Dict[str, Any]:
    """Convert AssetRecordLocators to dict for backwards compatibility."""
    base = ASSET_RECORD_LOCATORS_INSTANCE
    return {
        "sfn": base.sfn,
        "screen_container": base.screen_container,
        "list_grid": base.list_grid,
        "list_grid_header_text": base.list_grid_header_text,
        "list_grid_row": base.list_grid_row,
        "list_grid_cell": base.list_grid_cell,
        "list_grid_asset_column": base.list_grid_asset_column,
        "list_grid_placeholders": base.list_grid_placeholders,
        "list_grid_search_field": base.list_grid_search_field,
        "expand_left_button": base.expand_left_button,
        "expand_right_button": base.expand_right_button,
        "record_title": base.record_title,
        "record_code": base.record_code,
        "record_desc": base.record_desc,
        "tab": base.tab,
        "tab_code_prefix": base.tab_code_prefix,
        "tabs": base.tabs,
        "tab_kinds": base.tab_kinds,
        "ipm_tab": base.ipm_tab,
        "ipm_grid": base.grid,  # Uses base grid selector
        "ipm_add_button": base.ipm_add_button,
        "ipm_delete_button": base.ipm_delete_button,
        "ipm_clear_button": base.ipm_clear_button,
        "ipm_edit_button": base.ipm_edit_button,
        "ipm_save_button": base.ipm_save_button,
        "ipm_cancel_button": base.ipm_cancel_button,
        "ipm_run_filter_button": base.ipm_run_filter_button,
        "ipm_clear_filter_button": base.ipm_clear_filter_button,
        "ipm_export_button": base.ipm_export_button,
        "ipm_last_wo_field": base.ipm_last_wo_field,
        "ipm_code_field": base.ipm_code_field,
        "ipm_date_field": base.ipm_date_field,
        "ipm_period_field": base.ipm_period_field,
        "ipm_period_uom_field": base.ipm_period_uom_field,
        "ipm_filter_code_field": base.ipm_filter_code_field,
        "ipm_filter_date_field": base.ipm_filter_date_field,
        "ipm_filter_period_field": base.ipm_filter_period_field,
        "ipm_filter_period_uom_field": base.ipm_filter_period_uom_field,
        "ipm_filter_pm_type_field": base.ipm_filter_pm_type_field,
        "ipm_grid_row": base.ipm_grid_row,
        "ipm_grid_cell": base.ipm_grid_cell,
        "ipm_tab_code": base.ipm_tab_code,
        **base.get_grid_selectors(),
        "report_iframe": "iframe[src*='runtabreport']",
        "report_iframe_src_contains": "runtabreport",
        "record_fields": base.record_fields,
        "grid_columns": base.grid_columns,
        "filter_fields": base.filter_fields,
        "common_filter_fields": base.common_filter_fields,
        "record_view_tab_code": base.record_view_tab_code,
        "ipm_code_record_view_field": base.ipm_code_record_view_field,
    }

# Backwards-compatible dict exports
WO_LOCATORS = _wo_to_dict()
ASSET_LOCATORS = _asset_to_dict()
ASSET_RECORD_LOCATORS = _asset_record_to_dict()


# ============================================================
# COMMON LOCATORS (SSO, Navigation, Environments) - Kept in eam_locators.py
# ============================================================
# These remain in eam_locators.py as they are not part of the triplication issue:
# COMMON_LOCATORS, EAM_ENVIRONMENTS, DEFAULT_ENVIRONMENT, get_environment_config,
# SFN_MAP, ENVIRONMENT_DIFFS, ARCHIVED_EVENTS_LOCATORS, get_environment_diffs