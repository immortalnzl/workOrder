#!/bin/bash
# Launch Playwright Codegen for EAM interactive mapping
#
# Usage: ./launch_codegen.sh [TST|PRD] [TENANT_CODE]
#   ./launch_codegen.sh                 # TST (default)
#   ./launch_codegen.sh PRD             # Production
#   ./launch_codegen.sh TST MY_TENANT   # custom tenant code

# Activate venv
source .venv/bin/activate

# EAM environment. The host is the same for every environment; only the
# tenant code on the login URL differs.
ENVIRONMENT="${1:-TST}"
case "$ENVIRONMENT" in
  TST|PRD) ;;
  *) echo "Unknown environment '$ENVIRONMENT' (expected TST or PRD)" >&2; exit 1 ;;
esac

if [ "$ENVIRONMENT" = "PRD" ]; then
  DEFAULT_TENANT="QVMKX1703101517_PRD"
else
  DEFAULT_TENANT="QVMKX1703101517_TST"
fi
TENANT="${2:-$DEFAULT_TENANT}"

EAM_URL="https://se2.eam.hxgnsmartcloud.com/web/base/logindisp?tenant=${TENANT}"

echo "Launching Playwright Codegen for EAM..."
echo "Environment: $ENVIRONMENT"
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
