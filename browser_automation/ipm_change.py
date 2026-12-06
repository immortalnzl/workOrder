#!/usr/bin/env python3
"""
IPM Change Automation (local, no API)
=====================================
Batch-update IPM codes & dates across EAM assets from a spreadsheet, driving the
already-signed-in EAM browser (Chromium container) over Chrome DevTools Protocol.

This is a thin CLI wrapper around the canonical implementation in eam_export.py
(read_ipm_input, EAMExporter.change_ipm_schedules, process_ipm_changes,
write_ipm_results).  No HTTP API is involved - it connects to Chrome's CDP
directly and reuses the existing signed-in EAM session, so the chrome-profile
volume and the noVNC sign-in are preserved.

Input spreadsheet (first sheet, or a sheet named "IPM Changes"):
    Asset Number | Current IPM | New IPM Code | New IPM Date | Notes
Output spreadsheet:
    A sheet named "IPM Results" with one row per asset (Asset Number, Current
    IPM, New IPM Code, New IPM Date, Status, Error Message, Notes).  Status cells
    are colour-coded green (OK) / red (FAILED).

Usage:
    # Against the running Chromium container (session already signed in via noVNC)
    python ipm_change.py --input ipm_changes.xlsx --output ipm_results.xlsx \
        --cdp-endpoint http://localhost:9222 --environment TST

    # With SSO credentials for auto-recovery of an expired session
    python ipm_change.py --input ipm_changes.xlsx --output ipm_results.xlsx \
        --cdp-endpoint http://localhost:9222 --username you@example.com --password secret

    # Standalone (launches its own browser; credentials required)
    python ipm_change.py --input ipm_changes.xlsx --output ipm_results.xlsx \
        --username you@example.com --password secret

The same work is also available through the monitor UI:
  Import & Data -> IPM Change -> choose spreadsheet -> Run IPM Change
  (POSTs to the existing /export endpoint with action='ipm_change'; no new API
  endpoint is added.)
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from eam_export import process_ipm_changes  # noqa: E402


def parse_args():
    ap = argparse.ArgumentParser(
        description="Batch IPM change for EAM assets via browser automation (local, no API).")
    ap.add_argument("--input", required=True,
                    help='Input XLSX (sheet "IPM Changes": Asset Number, Current IPM, '
                         'New IPM Code, New IPM Date, Notes)')
    ap.add_argument("--output", required=True,
                    help="Output result XLSX (sheet 'IPM Results')")
    ap.add_argument("--cdp-endpoint", default=os.environ.get("CDP_ENDPOINT", "http://localhost:9222"),
                    help="Chrome CDP endpoint (reuse existing browser & session). "
                         "Omit to launch a fresh browser (credentials then required).")
    ap.add_argument("--environment", default=os.environ.get("EAM_ENVIRONMENT", "TST"),
                    help="EAM environment: TST or PRD")
    ap.add_argument("--tenant", default=None, help="Override the tenant code")
    ap.add_argument("--username", default=os.environ.get("EAM_USERNAME"),
                    help="SSO username (falls back to EAM_USERNAME)")
    ap.add_argument("--password", default=os.environ.get("EAM_PASSWORD"),
                    help="SSO password (falls back to EAM_PASSWORD)")
    return ap.parse_args()


def main():
    args = parse_args()
    asyncio.run(process_ipm_changes(
        input_path=args.input,
        output_path=args.output,
        cdp_endpoint=args.cdp_endpoint or None,
        environment=args.environment,
        tenant=args.tenant,
        username=args.username,
        password=args.password,
    ))


if __name__ == "__main__":
    main()
