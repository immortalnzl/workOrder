# Tab Analyzer Agent Spec

SHARED SPEC: Read /home/kasm-user/Documents/workOrder/eam_mapping/MAPPING_SPEC.md first.

GOAL: Analyze dumped HTML files for specific asset record sub-tabs using scrapling. Extract:
1. All buttons (text, tooltip/data-qtip, uft-id classes, tag)
2. All enterable fields (name, type, readonly, disabled, placeholder, label)
3. All tab codes (uft-id-tab-<code>) present
4. Grid structure (readonlygrid containers, row selectors)
5. Any IPM-related fields

INPUT: HTML files in /home/kasm-user/Documents/workOrder/eam_mapping/screens/ matching `alltabs_tab_<label>_OSOBJA.html`

OUTPUT: A JSON file `/home/kasm-user/Documents/workOrder/eam_mapping/tab_<label>_analysis.json` with:
```json
{
  "tab_label": "...",
  "tab_code": "...",
  "html_file": "...",
  "html_bytes": N,
  "buttons": [...],
  "fields": [...],
  "tab_codes": [...],
  "grid_count": N,
  "ipm_related_fields": [...]
}
```

SCRAPLING: Use `from scrapling import Selector` (NOT StealthyFetcher — curl_cffi not installed). `Selector(content=html)` then `.css("selector")`.

PYTHON: `/home/kasm-user/Documents/workOrder/browser_automation/.venv/bin/python`

Report back: tab label, button count, field count, IPM-related fields found, and confirm the JSON was written.