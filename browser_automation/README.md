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

Or use the launch script:

```sh
./launch_codegen.sh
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
4. Click Work -> Work Orders
5. Select "My Work Monitor" from search dropdown
6. Click refresh button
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

## Work Order Monitor Integration

The Import & Data tab now has:
- **🔗 Connect to EAM (Keep Session Alive)** - Opens EAM in a persistent popup window that maintains your session
- **📍 Launch Interactive Mapper** - Opens Playwright Codegen for locator mapping
- **▶ Run Playwright Export** - Triggers export via local server or shows manual command
- **📥 Import Downloaded XLSX** - Imports the exported file
- **Headless Mode** - Run browser in background
- **Use Existing Session** - Connect to Chrome via CDP (requires Chrome started with --remote-debugging-port=9222)7. Click export button to download XLSX
