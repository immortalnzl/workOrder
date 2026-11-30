#!/bin/bash
# Launch Playwright Codegen for EAM interactive mapping

# Activate venv
source .venv/bin/activate

# EAM Login URL (direct login page)
EAM_URL="https://se2.eam.hxgnsmartcloud.com/web/base/logindisp?tenant=QVMKX1703101517_TST"

echo "Launching Playwright Codegen for EAM..."
echo "URL: $EAM_URL"
echo ""
echo "Instructions:"
echo "1. Codegen will open a browser window"
echo "2. Sign in with your Microsoft credentials"
echo "3. Navigate to Work Orders (WSJOBS) and Assets (OSOBJA)"
echo "4. Click through records to capture locators"
echo "5. Copy generated code to eam_locators.py"
echo ""

playwright codegen --target=python --browser=chromium "$EAM_URL"
