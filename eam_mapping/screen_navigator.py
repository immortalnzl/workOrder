#!/usr/bin/env python3
"""
CDP-backed navigator for the 77 mapped EAM (NCAMIS) screen codes.

Connects to an already-signed-in Chrome session via CDP at
http://localhost:9222 and navigates the page to a screen's direct
loadmain URL by SYSTEM_FUNCTION_NAME code.

Usage:
    # Replace {EAMID} with a real session UUID from a signed-in browser
    EAMID=92505843-778b-409b-ad4a-18cadc370247 python3 screen_navigator.py navigate WSJOBS
    EAMID=... python3 screen_navigator.py all          # cycle through all 77 screens
    EAMID=... python3 screen_navigator.py all --module Work
    EAMID=... python3 screen_navigator.py codes        # list all codes

Requires: playwright (pip install playwright) + a Chromium with remote debugging
          launched on port 9222 (or already running via CDP).

Notes:
  * These are browser navigation URLs, not REST API endpoints. A signed-in
    session is required; EAM redirects anonymous requests to SSO/login.
  * EAM reuses a single tab iframe whose SYSTEM_FUNCTION_NAME can read back
    as SSRECV regardless of which screen was loaded. Screen identity is
    best confirmed from page title / nav_path rather than iframe src.
  * PRD-only screens (EWSWEB, WSJOBA) will not load on TST.
  * Replace {EAMID} before running — it is session-specific.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from playwright.async_api import async_playwright
except ImportError as exc:  # pragma: no cover
    print("Playwright is required: pip install playwright", file=sys.stderr)
    raise

SCRIPT_DIR = Path(__file__).resolve().parent
CODES_JSON = SCRIPT_DIR / "screen_codes_for_testing.json"
URLS_JSON = SCRIPT_DIR / "screen_urls_for_testing.json"

CDP_ENDPOINT = "http://localhost:9222"
DEFAULT_TENANT = "QVMKX1703101517_TST"
EAMID_ENV = "EAMID"


def load_codes() -> List[Dict[str, Any]]:
    """Return the list of screen code records."""
    if CODES_JSON.exists():
        return json.loads(CODES_JSON.read_text())["screens"]
    # Fallback: minimal inline list if the json is missing
    return [
        {"code": "WSJOBS", "screen": "Work Orders", "module": "Work"},
        {"code": "OSOBJA", "screen": "Assets", "module": "Equipment"},
    ]


def build_url(code: str, eamid: str, tenant: str = DEFAULT_TENANT) -> str:
    """Build the direct loadmain URL for a screen code."""
    return (
        f"https://se2.eam.hxgnsmartcloud.com/web/base/loadmain?"
        f"SYSTEM_FUNCTION_NAME={code}&USER_FUNCTION_NAME={code}&"
        f"CURRENT_TAB_NAME=&MENU_MODULE_KEY=0&removescreenflows=yes&"
        f"skipfirstfunccheck=true&isscreencache=true&initpath={code}&"
        f"uitheme=theme-default&eamid={eamid}&tenant={tenant}"
    )


async def get_page() -> Any:
    """Connect to CDP and return the first (signed-in) page."""
    from playwright.async_api import async_playwright

    playwright = await async_playwright().start()
    browser = await playwright.chromium.connect_over_cdp(CDP_ENDPOINT)
    contexts = browser.contexts
    if not contexts:
        raise RuntimeError("No browser contexts found via CDP")
    pages = contexts[0].pages
    if not pages:
        # Open a new page in the default context
        page = await contexts[0].new_page()
    else:
        page = pages[0]
    return page, browser, playwright


async def navigate_to_screen(
    code: str,
    eamid: Optional[str] = None,
    tenant: str = DEFAULT_TENANT,
    wait_ms: int = 8000,
) -> Dict[str, Any]:
    """
    Navigate the signed-in CDP page to the direct URL for a screen code.

    Returns a dict with: code, url, ok, title, url_after, error.
    """
    eamid = eamid or os.environ.get(EAMID_ENV)
    if not eamid or eamid == "{EAMID}":
        return {
            "code": code,
            "url": "",
            "ok": False,
            "error": f"EAMID not set. Set {EAMID_ENV} env var to a real session UUID.",
        }

    page, browser, playwright = await get_page()
    result: Dict[str, Any] = {"code": code, "url": "", "ok": False}

    try:
        url = build_url(code, eamid, tenant)
        result["url"] = url
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(wait_ms)
        result["title"] = await page.title()
        result["url_after"] = page.url
        result["ok"] = True
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)
    finally:
        await browser.close()
        await playwright.stop()

    return result


async def navigate_all(
    eamid: Optional[str] = None,
    module: Optional[str] = None,
    stop_on_error: bool = False,
    wait_ms: int = 8000,
) -> List[Dict[str, Any]]:
    """
    Cycle through all (or module-filtered) screen codes and navigate to each.

    Returns a list of result dicts.
    """
    codes = load_codes()
    if module:
        codes = [c for c in codes if c.get("module") == module]

    results: List[Dict[str, Any]] = []
    for rec in codes:
        code = rec["code"]
        print(f"[{code:>8}] {rec['screen']} ... ", end="", flush=True)
        res = await navigate_to_screen(code, eamid=eamid, wait_ms=wait_ms)
        res["screen"] = rec["screen"]
        res["module"] = rec.get("module")
        results.append(res)
        if res["ok"]:
            print(f"OK title={res.get('title')!r}")
        else:
            print(f"FAIL {res.get('error')!r}")
            if stop_on_error:
                break

    return results


def summarize(results: List[Dict[str, Any]]) -> None:
    total = len(results)
    ok = sum(1 for r in results if r["ok"])
    fail = total - ok
    print(f"\n=== Summary: {ok}/{total} OK, {fail} failed ===")
    for r in results:
        status = "OK " if r["ok"] else "FAIL"
        print(f"  {status} {r['code']:>8} | {r.get('screen','')}")


async def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: screen_navigator.py <navigate|all|codes> [code|module] [--module X] [--stop-on-error]")
        return 1

    command = sys.argv[1]
    eamid = os.environ.get(EAMID_ENV)

    if command == "codes":
        for rec in load_codes():
            print(f"{rec['code']:>8} | {rec.get('screen',''):<40} | {rec.get('module','')}")
        return 0

    if command == "navigate":
        if len(sys.argv) < 3:
            print("Usage: screen_navigator.py navigate <CODE>")
            return 1
        code = sys.argv[2].upper()
        res = await navigate_to_screen(code, eamid=eamid)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1

    if command == "all":
        module = None
        stop_on_error = False
        for arg in sys.argv[2:]:
            if arg == "--stop-on-error":
                stop_on_error = True
            elif arg.startswith("--module="):
                module = arg.split("=", 1)[1]
        results = await navigate_all(
            eamid=eamid, module=module, stop_on_error=stop_on_error
        )
        summarize(results)
        # Write results to a file
        out = SCRIPT_DIR / "navigation_results.json"
        out.write_text(json.dumps(results, indent=2))
        print(f"\nResults written to {out}")
        return 0

    print(f"Unknown command: {command}")
    return 1


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
    except KeyboardInterrupt:
        print("\nInterrupted.")
        exit_code = 130
    sys.exit(exit_code)
