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
}