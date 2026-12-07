# Issue Log - EAM Browser Automation Session

## Session Started: 2026-12-08

---

## Issue Template

### Issue #N: [Short Title]
**Date/Time:** YYYY-MM-DD HH:MM
**Context:** What was being attempted
**Error/Symptom:** What happened
**Root Cause:** (if known)
**Resolution:** What fixed it (or workaround)
**Related Files:** 

---

## Known Issues from Previous Sessions

### Issue #1: System locks out / session expires
**Context:** Long-running browser automation sessions
**Error/Symptom:** CDP connection drops, EAM session expires, or container becomes unreachable
**Workaround:** 
- Keep CDP connection alive with periodic heartbeats
- Reconnect logic in navigator/auth
- Use `--cdp-endpoint` to reuse existing Chrome container

### Issue #2: ExtJS loading mask intercepts clicks
**Context:** Clicking tabs/buttons in EAM
**Error/Symptom:** "intercepts pointer events" error
**Resolution:** 
- Wait for `div.x-mask:visible` to disappear before clicking
- Fallback to `force=True` click
- Implemented in `navigator.py:click_tab()` and `auth.py:wait_for_mask_clear()`

### Issue #3: IPM grid edit uses wrong save button
**Context:** IPM schedule changes
**Error/Symptom:** Save fails or saves wrong thing
**Resolution:** Fixed in `locators.py:275` - changed `ipm_save_button` from `uft-id-saverec` to `uft-id-savere`

### Issue #4: WSJOBS tab `tou` (Tools Usage) mask not clearing
**Context:** `map_workorder_screen.py` live capture
**Error/Symptom:** Script hangs on `tou` tab waiting for mask
**Status:** Needs investigation - may need longer timeout or different wait strategy

---

## New Issues This Session

### Issue #5: Successful stack startup
**Date/Time:** 2026-12-08
**Context:** Started Docker Compose stack with `docker compose up -d --build`
**Result:** All three containers healthy:
- chromium: Up, healthy (ports 9222, 9223, 6080)
- eam-server: Up, healthy (port 8765)
- monitor: Up, healthy (port 8080)
**Notes:** 
- CDP endpoint accessible at http://localhost:9222
- EAM server API at http://localhost:8765
- Monitor UI at http://localhost:8080
- noVNC console at http://localhost:6080

### Issue #6: SSO login required
**Date/Time:** 2026-12-08
**Context:** Chromium container opened EAM login URL on startup
**Status:** Browser is at Microsoft Entra ID SSO login page
**Action Required:** Sign in via noVNC console at http://localhost:6080/vnc.html
**Details:** 
- Current page: `https://login.microsoftonline.com/.../saml2?SAMLRequest=...`
- This is the SSO redirect from EAM
- After sign-in, the EAM session will persist in the chrome-profile volume
- The eam-server can then reuse this session via CDP
**Resolution:** User signed in via noVNC. Session now active on COMMON page.

### Issue #7: Missing json import in browser_service.py
**Date/Time:** 2026-12-08
**Context:** check_eam_session() returned "CDP unreachable" despite direct calls working
**Root Cause:** `_cdp_json()` function used `json.loads()` but `json` module was not imported
**Resolution:** Added `import json` to browser_service.py imports, rebuilt eam-server container
**Result:** Session detection now works - shows "EAM session active (2 tab(s))"

### Issue #8: No eamid in COMMON page URL
**Date/Time:** 2026-12-08
**Context:** navigate_to_screen requires eamid from current tab URL, but COMMON page has no eamid
**Discovery:** Clicking Assets tab loads OSOBJA in iframe with loadmain URL containing eamid
**Found eamid:** `954041a5-de7f-43f3-8c80-99bc5bc3b3a0`
**Solution:** Navigate to a screen via the EAM shell (click tab) to get real eamid, then use it for direct loadmain navigation

### Issue #9: Connection pool stale after navigation
**Date/Time:** 2026-12-08
**Context:** navigate_to_screen works once after restart, then fails with "Target page, context or browser has been closed"
**Root Cause:** Connection pool holds browser connection, but navigation may change/replace pages/contexts
**Workaround:** Restart eam-server between navigations, or use Playwright directly for testing
**Note:** This affects the /navigate endpoint but not the main export/IPM flows which use their own browser management

### Issue #10: COMMON page empty via Playwright page 0
**Date/Time:** 2026-12-08
**Context:** Playwright connected to context.pages[0] which was empty (no title, no tabs)
**Resolution:** Use context.pages[1] which had the actual EAM shell with correct title and tabs
**Note:** The browser has 2 pages on COMMON - page 0 is a blank placeholder, page 1 is the real shell

### Issue #11: All 13 WSJOBS tabs captured successfully
**Date/Time:** 2026-12-08
**Context:** Completed live mapping of WSJOBS screen tabs
**Result:** All 6 previously missing tabs now captured:
- tou (Tools Usage) - wso_tou_tools_usage_WSJOBS.html (823K)
- aco (Additional Costs) - wso_aco_additional_costs_WSJOBS.html (817K)
- clo (Closing) - wso_clo_closing_WSJOBS.html (823K)
- doc (Documents) - wso_doc_documents_WSJOBS.html (734K)
- cst (Cost Summary) - wso_cst_cost_summary_WSJOBS.html (893K)
- xer (Elec.Safe.Results) - wso_xer_elec_safe_results_WSJOBS.html (874K)
**Note:** Mask clearing worked for all tabs including tou which previously hung

### Issue #12: navigate_to_screen doesn't auto-extract eamid from COMMON page
**Date/Time:** 2026-12-08
**Context:** The /navigate endpoint tries to get eamid from current tab URL, but COMMON page has no eamid
**Root Cause:** eamid only appears in loadmain URLs after clicking a top-level tab (Assets, Work Orders, etc.)
**Fix Applied:** Updated `navigate_to_screen()` in `browser_service.py` to:
  1. Detect if on COMMON page (no eamid in URL)
  2. Click the appropriate top-level tab (Assets, Work Orders, etc.)
  3. Wait for iframe to load and extract eamid from iframe URL
  4. Use extracted eamid for loadmain navigation
**Status:** ✅ Works when connection pool is fresh

### Issue #13: Chromium auto-loads EAM login URL on startup
**Date/Time:** 2026-12-08
**Context:** Container opens EAM_LOGIN_URL by default, forcing TST environment
**User Request:** Don't auto-load - let user choose environment manually via noVNC
**Fix Applied:** 
  - `docker-compose.yml`: Changed `EAM_LOGIN_URL` default to empty string
  - `.env`: Added `EAM_LOGIN_URL=` (empty by default)
  - `chrome-entrypoint.sh` already had empty default
**Status:** ✅ Chromium now starts with blank page (`about:blank`)

### Issue #9 (revisited): Connection pool stale after navigation
**Date/Time:** 2026-12-08
**Context:** navigate_to_screen works once after restart, then fails with "Target page, context or browser has been closed"
**Root Cause:** Connection pool holds browser connection, but navigation changes pages/contexts
**Workaround:** Restart eam-server between navigations, or use Playwright directly for testing
**Note:** This affects the /navigate endpoint but not the main export/IPM flows which use their own browser management

### Issue #14: Asset search field in grid toolbar
**Date/Time:** 2026-12-08
**Context:** `open_asset_record` was scanning all rows linearly - slow and failed if asset not on first page
**Fix Applied:**
  - `locators.py`: Added `list_grid_search_field` selector with multiple fallbacks
  - `navigator.py`: Added search field fill before row scan in `open_asset_record`
**Status:** Selector added, needs testing to find exact working selector in EAM

*(Add new issues below as they occur)*
