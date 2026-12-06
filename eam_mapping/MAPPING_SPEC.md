# EAM Application Mapping — Shared Spec (8 Agents)

**Goal**: Map the complete EAM (Hexagon SmartCloud) application structure: top-bar tabs, all screens/functions, all iframes, and all enterable fields within iframes.

**Environment**: TST (`QVMKX1703101517_TST`), Chrome/159 via CDP at `http://localhost:9222`, already signed in.

**Working directory**: `/home/kasm-user/Documents/workOrder/eam_mapping/`

**Constraint**: Only Agent 1 does live browser navigation (it holds the signed-in session on the shared CDP page). Agents 2-7 analyze Agent 1's JSON dump using scrapling — no live clicking, no CDP conflicts. Agent 8 consolidates.

---

## Agent 1 — Live Navigation & Comprehensive Dump
**File**: `navigation_dump.json`

Connect to CDP at `http://localhost:9222`, use the existing signed-in page on `/web/base/COMMON`.

Tasks:
1. Map the **top bar navigation**: all top-level tabs, menu items, dropdowns. Record label, href/URL target, any `data-qtip` tooltip, `uft-id` class, `aria-owns`.
2. For each top-level navigation item that leads to a screen: navigate there, wait for the shell to settle, record:
   - Screen name / label
   - Full URL
   - `SYSTEM_FUNCTION_NAME` (from iframe URL or loadmain param)
   - Page title
3. For each screen, detect all **iframes**: src, id, name, `SYSTEM_FUNCTION_NAME` in src, whether it's a grid/record/report tab.
4. For each iframe, dump full inner HTML to a file: `screens/<sfn>_frame.html`
5. Also dump the top-level page HTML to `screens/top_level.html`
6. Save everything to `navigation_dump.json`:
   ```json
   {
     "top_bar": [{"label": "...", "href": "...", "tooltip": "...", "uft_id": "..."}],
     "screens": [{"name": "...", "url": "...", "sfn": "...", "iframe_html_file": "..."}],
     "iframes": [{"sfn": "...", "src": "...", "id": "...", "name": "...", "html_file": "..."}],
     "timestamp": "..."
   }
   ```

Tools: Playwright over CDP (reuse existing page). No scrapling needed here — raw Playwright DOM access.

---

## Agent 2 — Top Bar & Navigation Analyzer
**Reads**: `navigation_dump.json` + `screens/*.html`  
**Writes**: `top_bar_map.json`

Use scrapling (`AsyncFetcher` or `Selector`) to parse the top-level HTML and Agent 1's nav data. Produce:
- Complete top-bar hierarchy: tabs → dropdowns → menu items
- For each: label, target screen, URL, tooltip, CSS class, whether it has sub-items
- Group by module (Work, Assets, Parts, etc.)
- Note any tabs that didn't resolve to a screen

---

## Agent 3 — Screen & Function Enumerator
**Reads**: `navigation_dump.json`  
**Writes**: `screen_function_map.json`

From Agent 1's screen list, produce:
- Each screen: name, URL, `SYSTEM_FUNCTION_NAME`, module grouping
- Whether the screen is a list/grid view, record view, or report
- Navigation path to reach it (which top tab → which sub-item)
- Any screens that failed to load or redirect

---

## Agent 4 — Iframe & Frame Scanner
**Reads**: `navigation_dump.json` + `screens/*.html`  
**Writes**: `iframe_map.json`

Use scrapling to parse each `screens/<sfn>_frame.html`. Produce:
- For each iframe: sfn, src, id, name, dimensions, whether it contains a grid/form/report
- Parent-child relationships between iframes
- Which screens have nested iframes vs. single frame
- `SYSTEM_FUNCTION_NAME` values per iframe

---

## Agent 5 — Enterable Field Scanner
**Reads**: `screens/*.html`  
**Writes**: `field_map.json`

Use scrapling `Selector` on each iframe HTML. For every `<input>`, `<select>`, `<textarea>`, `[contenteditable="true"]`:
- Field name (`name` attribute)
- Field type (`input type`, select, textarea)
- Label (from associated `<label>`, `aria-label`, `data-qtip`, or nearby text)
- Placeholder text
- Readonly/disabled status
- Which iframe/sfn it belongs to
- Whether it appears to be a date field, dropdown, text field, checkbox

Group fields by iframe/sfn. Flag fields that look like they accept user input (not readonly/hidden).

---

## Agent 6 — Tab Structure Mapper
**Reads**: `screens/*.html`  
**Writes**: `tab_structure_map.json`

Use scrapling to find tab strips within each screen iframe. Produce:
- For each screen with tabs: tab labels, tab codes (`uft-id-tab-<code>`), tab order
- Which tab is active by default
- What content each tab reveals (grid kind, report, empty)
- Record-view tab structures (like IPM Schedules `ppm`, Events `evt`, etc.)

---

## Agent 7 — Button & Action Scanner
**Reads**: `screens/*.html`  
**Writes**: `button_action_map.json`

Use scrapling to find all `<button>`, `<a>`, `[role="button"]`, `div.x-btn` elements. Produce:
- Button text/label
- Tooltip (`data-qtip`)
- CSS class (`uft-id-*`, `x-btn-icon-el.*`)
- Which iframe/sfn it's in
- Likely action (save, cancel, edit, delete, export, expand, etc.)
- Grid toolbar buttons vs. record toolbar buttons vs. top toolbar buttons

---

## Agent 8 — Consolidation & Final Report
**Reads**: All `*_map.json` files + `navigation_dump.json`  
**Writes**: `eam_application_map.md` + `eam_application_map.json`

Produce a single comprehensive report:
1. **Top-bar navigation** (all modules, tabs, menu items)
2. **Screen inventory** (name, URL, sfn, how to reach)
3. **Iframe atlas** (each sfn, its frame structure, nesting)
4. **Field catalog** (all enterable fields grouped by screen/iframe, with types)
5. **Tab structures** (sub-tabs per screen)
6. **Button/action inventory** (grouped by screen and toolbar)
7. **Recommended next steps** for IPM change workflow (which screens/fields are relevant)

Format: human-readable markdown + machine-readable JSON.

---

## Scrapling Usage
Scrapling `0.5.2` is installed. Use `from scrapling import AsyncFetcher, Selector`. Note: `StealthyFetcher` requires `curl_cffi` which is NOT installed — use `AsyncFetcher` or `Selector` only. For local HTML files, use `Selector` directly on file content.

## CDP Endpoint
`http://localhost:9222` (host-published port, maps to container 9223 via proxy)
