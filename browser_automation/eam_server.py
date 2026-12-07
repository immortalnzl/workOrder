#!/usr/bin/env python3
"""
EAM Export HTTP Server
======================
A simple HTTP server that can trigger the Playwright export from the browser.
Run this in a terminal, then the "Run Playwright Export" button in the 
Work Order Monitor can call it via fetch().

Usage:
    python eam_server.py --port 8765

Then in the browser, the export button will POST to http://localhost:8765/export
"""

import asyncio
import json
import sys
import os
import time
import uuid
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
import urllib.parse
import threading
import subprocess
import openpyxl
from openpyxl.styles import Font, PatternFill

# Add parent directory to path
BASE_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(BASE_DIR))

try:
    from eam_export import EAMExporter, process_ipm_changes
    from eam_locators import EAM_ENVIRONMENTS, DEFAULT_ENVIRONMENT, get_environment_config
except ImportError:
    print("Could not import EAMExporter/process_ipm_changes. Make sure eam_export.py is in the same directory.")
    sys.exit(1)

# RecorderEngine is the live-recording / playback engine (built in parallel in
# recorder.py).  Import it guarded so this server can still start and serve the
# existing endpoints before recorder.py exists.  The engine exposes:
#
#   RecorderEngine(storage_dir=None)              # one shared instance
#   engine.start_recording(base_url, environment, tenant, name, description,
#                          cdp_endpoint=None) -> {"session_id": ..., "status": "live", ...}
#   engine.add_step(session_id, step)             # append a step to a live session
#   engine.stop_recording(session_id) -> dict     # finalize + save to disk
#   engine.run_recording_sync(recording_id, cdp_endpoint=None, headless=False,
#                             username=None, password=None) -> dict  # playback
#   engine.list_recordings() / get_recording(id) / delete_recording(id)
#
# A single shared RECORDER_ENGINE is created below; it manages its own
# in-memory sessions (session_id -> recording) via start_recording/stop_recording.
try:
    from recorder import RecorderEngine
except ImportError:  # pragma: no cover - recorder.py arrives in parallel
    RecorderEngine = None

# One shared engine manages all live recording sessions and persisted
# recordings.  It may be None if recorder.py is absent, in which case the
# recording endpoints return 503.


# Default Chrome DevTools Protocol endpoint.  Inside Docker Compose this is
# the `chromium` service; on a workstation it is the locally launched Chrome.
# The browser UI can override it per-request by passing `endpoint`.
DEFAULT_CDP_ENDPOINT = os.environ.get('CDP_ENDPOINT', 'http://127.0.0.1:9222').strip()

# The EAM host.  Used to decide which browser tabs belong to EAM and which
# cookies have to go when the connection is cancelled.
DEFAULT_EAM_BASE_URL = os.environ.get(
    'EAM_BASE_URL', 'https://se2.eam.hxgnsmartcloud.com').strip()

# Microsoft Entra ID hosts.  The EAM session itself lives in a cookie on the
# EAM host, but the SSO token that silently re-authenticates it lives on one
# of these - so both have to be cleared for a sign-out to stick.
SSO_DOMAINS = (
    'login.microsoftonline.com',
    'login.microsoft.com',
    'login.live.com',
)

# Directory where finished exports are written.  In Docker this is a mounted
# volume so the XLSX survives a restart of the container.
EXPORT_DIR = Path(os.environ.get('EXPORT_DIR', str(BASE_DIR))).resolve()
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

# Recordings are stored as JSON files next to the exports: EXPORT_DIR/recordings
# (e.g. /data/recordings/ when EXPORT_DIR=/data).  Shared with recorder.py.
RECORDING_DIR = EXPORT_DIR / 'recordings'
RECORDING_DIR.mkdir(parents=True, exist_ok=True)

# IPM change input/result spreadsheets live under EXPORT_DIR/ipm_changes.
IPM_CHANGE_DIR = EXPORT_DIR / 'ipm_changes'
IPM_CHANGE_DIR.mkdir(parents=True, exist_ok=True)

# One shared engine manages all live recording sessions and persisted
# recordings.  It may be None if recorder.py is absent, in which case the
# recording endpoints return 503.
if RecorderEngine is not None:
    RECORDER_ENGINE = RecorderEngine(storage_dir=RECORDING_DIR)
else:
    RECORDER_ENGINE = None

# Tracks the state of the most recent export so the browser can poll for
# completion and then download the finished file automatically.
EXPORT_STATE = {
    'status': 'idle',      # idle | running | done | failed
    'output': None,        # absolute path of the finished file
    'fileName': None,      # basename to save as in the browser
    'error': None,
    'startedAt': None,
    'finishedAt': None,
    'done': 0,
    'total': 0,
    'workOrderCount': 0,
    'assetCount': 0,
    'environment': DEFAULT_ENVIRONMENT,
    'tenant': None,
}
STATE_LOCK = threading.Lock()


def set_export_state(**kwargs):
    with STATE_LOCK:
        EXPORT_STATE.update(kwargs)


# Tracks the state of the most recent IPM change job, kept separate from
# EXPORT_STATE so exports and IPM changes can be tracked independently.
# status: idle | running | done | failed
IPM_JOB_STATE = {
    'status': 'idle',
    'output': None,        # absolute path of the finished result file
    'fileName': None,      # basename to save as in the browser
    'input': None,         # absolute path of the written input file
    'job_id': None,        # id of the current/most recent job
    'error': None,
    'startedAt': None,
    'finishedAt': None,
    'done': 0,
    'total': 0,
    'environment': None,
    'tenant': None,
}
IPM_STATE_LOCK = threading.Lock()


def set_ipm_state(**kwargs):
    with IPM_STATE_LOCK:
        IPM_JOB_STATE.update(kwargs)


def _write_ipm_input(path: Path, rows: list) -> None:
    """Write the IPM change rows to an 'IPM Changes' input sheet.

    Headers (IPM_CHANGE_SPEC.md section 1):
    Asset Number, Current IPM, New IPM Code, New IPM Date, Notes
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "IPM Changes"
    headers = ["Asset Number", "Current IPM", "New IPM Code", "New IPM Date", "Notes"]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(
            start_color="4472C4", end_color="4472C4", fill_type="solid")
    for row_idx, row in enumerate(rows, 2):
        ws.cell(row=row_idx, column=1, value=row.get('Asset Number', ''))
        ws.cell(row=row_idx, column=2, value=row.get('Current IPM', ''))
        ws.cell(row=row_idx, column=3, value=row.get('New IPM Code', ''))
        ws.cell(row=row_idx, column=4, value=row.get('New IPM Date', ''))
        ws.cell(row=row_idx, column=5, value=row.get('Notes', ''))
    wb.save(str(path))


# ---------------------------------------------------------------------------
# Recording state
# ---------------------------------------------------------------------------

# Live recording session ids tracked by this server.  The RecorderEngine
# itself owns the session -> recording mapping (start_recording/stop_recording);
# this set just lets the server know which sessions are currently active.
RECORDING_SESSIONS = set()
SESSIONS_LOCK = threading.Lock()

# Recording run state: recording_id -> state dict (mirrors EXPORT_STATE).
# status: idle | running | done | failed
RECORDING_RUN_STATE = {}
RUN_STATE_LOCK = threading.Lock()


def _recording_path(recording_id):
    return RECORDING_DIR / f"{recording_id}.json"


def _save_recording(recording):
    path = _recording_path(recording['id'])
    path.write_text(json.dumps(recording, indent=2))
    return path


def _load_recording(recording_id):
    path = _recording_path(recording_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _list_recordings():
    recordings = []
    if RECORDING_DIR.exists():
        for path in sorted(RECORDING_DIR.glob('*.json')):
            try:
                rec = json.loads(path.read_text())
            except Exception:
                continue
            recordings.append({
                'id': rec.get('id') or path.stem,
                'name': rec.get('name'),
                'description': rec.get('description'),
                'environment': rec.get('environment'),
                'created_at': rec.get('created_at'),
                'step_count': len(rec.get('steps') or []),
            })
    return recordings


def set_recording_run_state(recording_id, **kwargs):
    with RUN_STATE_LOCK:
        state = RECORDING_RUN_STATE.setdefault(recording_id, {
            'status': 'idle',
            'error': None,
            'startedAt': None,
            'finishedAt': None,
        })
        state.update(kwargs)


def _recording_id_from_route(route):
    parts = [p for p in route.split('/') if p]
    if len(parts) == 2 and parts[0] == 'recordings':
        return parts[1]
    return None


def _recording_run_route(route):
    parts = [p for p in route.split('/') if p]
    if len(parts) == 3 and parts[0] == 'recordings' and parts[2] == 'run':
        return parts[1]
    return None


def check_cdp(endpoint: str):
    """Check whether a Chrome DevTools Protocol endpoint is reachable.

    Returns (reachable, detail).  Uses the HTTP /json/version endpoint that
    Chrome exposes on its remote-debugging port.
    """
    import urllib.request
    import urllib.error

    url = endpoint.rstrip('/') + '/json/version'
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        browser = data.get('Browser', 'Chrome')
        return True, browser
    except urllib.error.HTTPError as exc:
        return False, f'HTTP {exc.code}'
    except Exception as exc:
        return False, str(exc)


def _cdp_json(endpoint: str, path: str, timeout: int = 5):
    """Fetch a JSON document from the DevTools HTTP endpoint.

    Returns the parsed document, or None when the endpoint is unreachable.
    """
    import urllib.request

    url = endpoint.rstrip('/') + path
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except Exception:
        return None


def _is_sso_url(url: str) -> bool:
    """True when the URL points at one of the Microsoft Entra ID hosts."""
    lowered = (url or '').lower()
    return any(domain in lowered for domain in SSO_DOMAINS)


def _is_eam_url(url: str, base_url: str = DEFAULT_EAM_BASE_URL) -> bool:
    """True when the URL points at the EAM host."""
    host = urlparse(base_url).netloc.lower()
    return bool(host) and host in (url or '').lower()


def check_eam_session(endpoint: str, base_url: str = DEFAULT_EAM_BASE_URL):
    """Check whether the browser holds a signed-in EAM session.

    A signed-in session means the browser has a tab open on the EAM host that
    is *not* the login page.  The DevTools /json/list endpoint exposes every
    open tab, so no Playwright connection is needed - which keeps this check
    cheap enough to poll every few seconds.

    Returns (signed_in, detail, has_session_tabs).  The third value says
    whether there is anything to cancel at all - an EAM or sign-in tab is
    open, even if the sign-in has not finished yet.
    """
    targets = _cdp_json(endpoint, '/json/list')
    if targets is None:
        return False, 'CDP unreachable', False

    host = urlparse(base_url).netloc.lower()
    eam_tabs = []
    sso_tabs = []
    for target in targets:
        if target.get('type') != 'page':
            continue
        url = target.get('url') or ''
        if host and host in url.lower():
            eam_tabs.append(target)
        elif _is_sso_url(url):
            sso_tabs.append(target)

    has_session_tabs = bool(eam_tabs or sso_tabs)

    if not eam_tabs:
        if sso_tabs:
            # The EAM tab bounced to the identity provider - the sign-in is
            # in progress but not finished.
            return False, 'Sign-in in progress', has_session_tabs
        return False, 'No EAM tab open', has_session_tabs

    # A tab sitting on the login page means the session is not established.
    for target in eam_tabs:
        if 'logindisp' not in (target.get('url') or '').lower():
            return True, f"EAM session active ({len(eam_tabs)} tab(s))", has_session_tabs

    return False, 'EAM tab is on the login page', has_session_tabs


def disconnect_eam_session(endpoint: str, base_url: str = DEFAULT_EAM_BASE_URL):
    """End the EAM session in the browser.

    Three things happen, in this order:

    1. A blank safety tab is opened.  Chrome exits when its last tab is
       closed, so this guarantees the browser survives the disconnect.
    2. The EAM cookies and the Microsoft SSO cookies are cleared, so the next
       sign-in really does require credentials again.
    3. Every tab on the EAM host is closed, so the shell is gone.

    The browser itself is deliberately left running - killing it would throw
    away the persistent profile and the whole point of the shared session.

    Returns a dict describing what was done.
    """
    result = {'closedTabs': 0, 'cookiesCleared': 0, 'errors': []}

    targets = _cdp_json(endpoint, '/json/list')
    if targets is None:
        result['errors'].append('CDP unreachable')
        return result

    host = urlparse(base_url).netloc.lower()

    # 1. Safety tab.  Without it, closing the last EAM tab would take the
    #    whole browser (and the signed-in profile) down with it.  Reuse an
    #    existing blank tab when there is one, so repeated disconnects do not
    #    pile up blank tabs.
    if not _ensure_blank_tab(endpoint):
        result['errors'].append('could not open a safety tab')

    # 2. Clear the cookies first, while Chrome is definitely still alive.
    #    This needs a CDP session, because the DevTools HTTP endpoint has no
    #    cookie API.
    try:
        result['cookiesCleared'] = _clear_cookies(endpoint, host)
    except Exception as exc:
        result['errors'].append(f'cookies: {exc}')

    # 3. Close the EAM tabs.  /json/close/<target-id> is the DevTools HTTP
    #    way to close a tab; it works without a Playwright connection.
    #    Tabs sitting on the identity provider are closed too - they are part
    #    of the same sign-in flow.
    for target in targets:
        if target.get('type') != 'page':
            continue
        url = target.get('url') or ''
        on_eam = bool(host) and host in url.lower()
        on_sso = _is_sso_url(url)
        if not (on_eam or on_sso):
            continue
        target_id = target.get('id')
        if not target_id:
            continue
        import urllib.request
        import urllib.error
        try:
            with urllib.request.urlopen(
                    f"{endpoint.rstrip('/')}/json/close/{target_id}", timeout=5) as resp:
                resp.read()
            result['closedTabs'] += 1
        except urllib.error.HTTPError as exc:
            result['errors'].append(f'close {target_id}: HTTP {exc.code}')
        except Exception as exc:
            result['errors'].append(f'close {target_id}: {exc}')

    return result


def _extract_eamid_from_url(url: str) -> str | None:
    """Pull the session ``eamid`` UUID out of a loadmain URL, if present."""
    if not url:
        return None
    try:
        from urllib.parse import urlparse, parse_qs
        qs = parse_qs(urlparse(url).query)
        vals = qs.get('eamid')
        if vals:
            return vals[0]
    except Exception:
        pass
    return None


def navigate_to_screen(
    endpoint: str,
    code: str,
    eamid: str | None = None,
    environment: str = 'TST',
    base_url: str = DEFAULT_EAM_BASE_URL,
) -> dict:
    """Navigate the container's signed-in Chrome to an EAM screen by code.

    Builds the direct ``loadmain`` URL for the given
    ``SYSTEM_FUNCTION_NAME`` / ``USER_FUNCTION_NAME`` code and navigates an
    existing EAM page tab to it, so the screen opens inside the browser that
    already holds the signed-in EAM session (the one established via "Connect
    to EAM" on the Import & Data page).

    ``eamid`` is the session UUID that appears in loadmain URLs.  When it is
    not supplied, it is extracted from the current EAM tab's URL.  When it
    cannot be found at all, the call fails with a clear error asking the user
    to supply it.

    Returns a dict with ``ok``, ``code``, ``url``, and optional ``error``.
    """
    import asyncio
    from playwright.async_api import async_playwright

    result = {'ok': False, 'code': code, 'url': '', 'errors': []}

    # Resolve the tenant for the URL.
    env_cfg = get_environment_config(environment=environment)
    tenant = env_cfg['tenant'] if env_cfg else None
    if not tenant:
        tenant = 'QVMKX1703101517_TST' if str(environment).upper() == 'TST' else 'QVMKX1703101517_PRD'

    async def run():
        playwright = await async_playwright().start()
        try:
            browser = await playwright.chromium.connect_over_cdp(endpoint)
            try:
                # Find an existing EAM page tab (not the login page) and grab
                # its eamid from the current URL.
                target_page = None
                current_eamid = None
                host = urlparse(base_url).netloc.lower()
                for context in browser.contexts:
                    for page in context.pages:
                        url = (page.url or '').lower()
                        if not host or host not in url:
                            continue
                        if 'logindisp' in url:
                            continue
                        if not current_eamid:
                            current_eamid = _extract_eamid_from_url(page.url or '')
                        target_page = page
                        break
                    if target_page:
                        break

                # Resolve the eamid: parameter > current tab > fail.
                resolved_eamid = eamid or current_eamid
                if not resolved_eamid:
                    result['errors'].append(
                        'No EAM session ID (eamid) could be found. '
                        'Open the Import & Data page, connect to EAM, then '
                        'enter the eamid from a loadmain URL, or sign in first.'
                    )
                    return

                # Build the loadmain URL.
                url = (
                    f"{base_url.rstrip('/')}/web/base/loadmain?"
                    f"SYSTEM_FUNCTION_NAME={code}&USER_FUNCTION_NAME={code}&"
                    f"CURRENT_TAB_NAME=&MENU_MODULE_KEY=0&removescreenflows=yes&"
                    f"skipfirstfunccheck=true&isscreencache=true&initpath={code}&"
                    f"uitheme=theme-default&eamid={resolved_eamid}&tenant={tenant}"
                )
                result['url'] = url

                if not target_page:
                    result['errors'].append('No EAM page tab found to navigate.')
                    return

                # Navigate the existing EAM page.
                try:
                    await target_page.goto(url, wait_until='domcontentloaded', timeout=30000)
                    result['ok'] = True
                except Exception as exc:
                    result['errors'].append(f'navigate: {exc}')
            finally:
                await browser.close()
        finally:
            await playwright.stop()

    asyncio.run(run())
    return result


def _open_blank_tab(endpoint: str) -> bool:
    """Open a blank tab in the browser.

    Chrome shuts down when its last tab is closed, so a spare tab keeps it
    alive while the EAM tabs are being closed.  Returns True on success.
    """
    return _open_tab(endpoint, 'about:blank')


def _ensure_blank_tab(endpoint: str) -> bool:
    """Make sure the browser has at least one blank tab.

    An existing blank tab is reused, so repeated disconnects do not leave a
    trail of empty tabs behind.  Returns True when a blank tab is available.
    """
    targets = _cdp_json(endpoint, '/json/list')
    if targets is not None:
        for target in targets:
            if target.get('type') != 'page':
                continue
            url = (target.get('url') or '').lower()
            if url in ('about:blank', 'chrome://newtab/'):
                return True
    return _open_blank_tab(endpoint)


def _open_tab(endpoint: str, url: str) -> bool:
    """Open a tab at the given URL in the browser.

    Returns True on success.
    """
    import urllib.request
    import urllib.error

    target = f"{endpoint.rstrip('/')}/json/new?{urllib.parse.quote(url, safe='')}"
    # Chrome only accepts PUT on /json/new; older builds allowed GET.
    for method in ('PUT', 'GET'):
        try:
            request = urllib.request.Request(target, method=method)
            with urllib.request.urlopen(request, timeout=5) as resp:
                resp.read()
            return True
        except urllib.error.HTTPError:
            continue
        except Exception:
            continue
    return False


def connect_eam_session(endpoint: str, login_url: str):
    """Point the browser at the EAM login page.

    After a disconnect the browser is left on a blank tab, so the noVNC
    console would show nothing useful.  This navigates the browser to the EAM
    login URL, which is what the user then signs in through.

    An existing EAM/SSO tab is reused when there is one, so repeatedly
    clicking Connect does not pile up tabs.

    Returns a dict describing what was done.
    """
    result = {'opened': False, 'url': login_url, 'errors': []}

    if not login_url:
        result['errors'].append('no login URL supplied')
        return result

    # Reuse an existing EAM/SSO tab if there is one.
    try:
        if _navigate_existing_tab(endpoint, login_url):
            result['opened'] = True
            result['reused'] = True
            return result
    except Exception as exc:
        result['errors'].append(f'navigate: {exc}')

    if _open_tab(endpoint, login_url):
        result['opened'] = True
    else:
        result['errors'].append('could not open a tab')

    return result


def _navigate_existing_tab(endpoint: str, url: str) -> bool:
    """Navigate an existing tab to the given URL.

    An EAM/SSO tab is preferred, but a blank tab is reused too - that is the
    safety tab a disconnect leaves behind, and reusing it stops tabs from
    piling up.

    Returns True when a tab was found and navigated.
    """
    import asyncio
    from playwright.async_api import async_playwright

    async def run():
        playwright = await async_playwright().start()
        try:
            browser = await playwright.chromium.connect_over_cdp(endpoint)
            try:
                candidates = []
                for context in browser.contexts:
                    for page in context.pages:
                        current = (page.url or '').lower()
                        if _is_sso_url(current) or _is_eam_url(current):
                            candidates.insert(0, page)
                        elif current in ('about:blank', 'chrome://newtab/'):
                            candidates.append(page)

                for page in candidates:
                    try:
                        await page.goto(url, wait_until='domcontentloaded',
                                        timeout=30000)
                        return True
                    except Exception:
                        continue
                return False
            finally:
                # Disconnect only - closing the browser would kill Chrome.
                await browser.close()
        finally:
            await playwright.stop()

    return asyncio.run(run())


def _clear_cookies(endpoint: str, eam_host: str) -> int:
    """Delete the EAM and SSO cookies from the browser.

    Returns the number of cookies that were removed.
    """
    import asyncio
    import re
    from playwright.async_api import async_playwright

    # Match the EAM host and the SSO hosts, with or without a leading dot.
    domains = [d for d in ([eam_host.lower()] if eam_host else []) + list(SSO_DOMAINS)]
    domain_re = re.compile(
        r'^(?:.*\.)?(?:' + '|'.join(re.escape(d) for d in domains) + r')$',
        re.IGNORECASE)

    async def run():
        playwright = await async_playwright().start()
        try:
            browser = await playwright.chromium.connect_over_cdp(endpoint)
            try:
                removed = 0
                for context in browser.contexts:
                    for cookie in await context.cookies():
                        domain = (cookie.get('domain') or '').lstrip('.')
                        if not domain_re.match(domain):
                            continue
                        await context.clear_cookies(
                            name=cookie['name'],
                            domain=cookie.get('domain'),
                            path=cookie.get('path') or '/',
                        )
                        removed += 1
                return removed
            finally:
                # Disconnect only - closing the browser would kill Chrome and
                # destroy the persistent profile.
                await browser.close()
        finally:
            await playwright.stop()

    return asyncio.run(run())


class EAMExportHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def _send_json(self, code, payload):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def _read_json_body(self):
        content_length = int(self.headers.get('Content-Length', 0) or 0)
        body = self.rfile.read(content_length).decode('utf-8') if content_length else ''
        try:
            return json.loads(body) if body.strip() else {}
        except json.JSONDecodeError:
            return None

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path

        if route == '/status':
            # Return the IPM change job state while a job is running or has
            # finished (running/done/failed), otherwise the export state.  This
            # keeps one polling URL for both features; the IPM state carries
            # done/total for the monitor's progress bar.
            with IPM_STATE_LOCK:
                ipm_state = dict(IPM_JOB_STATE)
            if ipm_state.get('status') in ('running', 'done', 'failed'):
                self._send_json(200, ipm_state)
                return
            with STATE_LOCK:
                state = dict(EXPORT_STATE)
            self._send_json(200, state)
            return

        if route == '/cdp-status':
            # Report whether a Chrome instance with remote debugging is
            # reachable, so the monitor can show an accurate connection badge.
            # An empty `endpoint` means "use the server's configured default".
            endpoint = parse_qs(urlparse(self.path).query).get('endpoint', [''])[0].strip()
            endpoint = endpoint or DEFAULT_CDP_ENDPOINT
            reachable, detail = check_cdp(endpoint)
            payload = {'reachable': reachable, 'endpoint': endpoint, 'detail': detail}
            if reachable:
                # "Reachable" only means Chrome is up.  The badge should say
                # whether EAM is actually signed in, so check that too.
                signed_in, session_detail, has_session = check_eam_session(endpoint)
                payload['signedIn'] = signed_in
                payload['sessionDetail'] = session_detail
                payload['hasSession'] = has_session
            else:
                payload['signedIn'] = False
                payload['sessionDetail'] = detail
                payload['hasSession'] = False
            self._send_json(200, payload)
            return

        if route == '/environments':
            # List the selectable EAM environments (TST / PRD) and their
            # resolved login URLs so the monitor can populate its picker.
            self._send_json(200, {
                'default': DEFAULT_ENVIRONMENT,
                'environments': {
                    key: get_environment_config(environment=key)
                    for key in sorted(EAM_ENVIRONMENTS)
                },
            })
            return

        if route == '/download':
            with STATE_LOCK:
                output = EXPORT_STATE.get('output')
                file_name = EXPORT_STATE.get('fileName')
                status = EXPORT_STATE.get('status')
            if status != 'done' or not output:
                # Fall back to a finished IPM change job's result file so the
                # same /download URL serves both features.
                with IPM_STATE_LOCK:
                    ipm_status = IPM_JOB_STATE.get('status')
                    ipm_output = IPM_JOB_STATE.get('output')
                    ipm_file_name = IPM_JOB_STATE.get('fileName')
                if ipm_status == 'done' and ipm_output:
                    output, file_name, status = ipm_output, ipm_file_name, ipm_status
                else:
                    self._send_json(409, {'error': 'No completed export available yet'})
                    return
            path = Path(output)
            if not path.exists():
                self._send_json(404, {'error': f'Export file missing: {output}'})
                return
            data = path.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Content-Disposition', f'attachment; filename="{file_name or path.name}"')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)
            return

        if route == '/':
            self._send_json(200, {'service': 'EAM Export Server', 'status': 'ok'})
            return

        if route == '/recordings':
            self._send_json(200, {'recordings': _list_recordings()})
            return

        recording_id = _recording_id_from_route(route)
        if recording_id is not None:
            rec = _load_recording(recording_id)
            if rec is None:
                self._send_json(404, {'error': f'Recording not found: {recording_id}'})
                return
            self._send_json(200, rec)
            return

        self.send_error(404)

    def do_POST(self):
        route = urlparse(self.path).path
        if route == '/export':
            content_length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(content_length).decode('utf-8')

            try:
                params = json.loads(body)
            except json.JSONDecodeError:
                self.send_error(400, 'Invalid JSON')
                return

            action = (params.get('action') or '').strip()
            if action == 'ipm_change':
                # IPM change batch: rows come inline in the request body.
                # No new endpoint - this reuses the existing /export handler.
                rows = params.get('rows') or []
                if not isinstance(rows, list):
                    self._send_json(400, {'error': 'rows must be a list of dicts'})
                    return

                job_id = str(uuid.uuid4())
                environment = (params.get('environment') or '').strip() or DEFAULT_ENVIRONMENT
                tenant = (params.get('tenant') or '').strip() or None
                file_name = (params.get('fileName') or
                             f'ipm_change_{job_id}_result.xlsx').strip()
                cdp_endpoint = (params.get('cdpEndpoint') or '').strip() or DEFAULT_CDP_ENDPOINT
                username = (params.get('username') or '').strip() or os.environ.get('EAM_USERNAME')
                password = (params.get('password') or '').strip() or os.environ.get('EAM_PASSWORD')

                # Persist the input rows as an XLSX so the background thread
                # can read them back (jobs are keyed by job_id, so concurrent
                # jobs never overwrite each other's files).
                input_path = IPM_CHANGE_DIR / f'{job_id}_input.xlsx'
                output_path = IPM_CHANGE_DIR / f'{job_id}_result.xlsx'
                _write_ipm_input(input_path, rows)

                set_ipm_state(status='running', job_id=job_id, fileName=file_name,
                              input=str(input_path), output=None, error=None,
                              startedAt=time.time(), done=0, total=len(rows),
                              environment=environment, tenant=tenant)
                thread = threading.Thread(
                    target=self.run_ipm_change,
                    args=(job_id, str(input_path), str(output_path), cdp_endpoint,
                          environment, tenant, username, password),
                    daemon=True)
                thread.start()
                self.send_response(202)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(json.dumps({
                    'status': 'started',
                    'job_id': job_id,
                }).encode())
                return

            # Run export in background thread
            set_export_state(status='running', error=None, output=None,
                             fileName=None, startedAt=time.time())
            thread = threading.Thread(target=self.run_export, args=(params,), daemon=True)
            thread.start()

            self.send_response(202)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({'status': 'started', 'message': 'Export started in background'}).encode())
        elif route == '/connect':
            # Point the browser at the EAM login page.  After a disconnect the
            # browser sits on a blank tab, so the noVNC console would show
            # nothing to sign in to.
            content_length = int(self.headers.get('Content-Length', 0) or 0)
            body = self.rfile.read(content_length).decode('utf-8') if content_length else ''
            try:
                params = json.loads(body) if body.strip() else {}
            except json.JSONDecodeError:
                params = {}

            endpoint = (params.get('cdpEndpoint') or '').strip() or DEFAULT_CDP_ENDPOINT
            login_url = (params.get('loginUrl') or '').strip()

            reachable, detail = check_cdp(endpoint)
            if not reachable:
                self._send_json(503, {
                    'status': 'failed',
                    'error': f'CDP unreachable: {detail}',
                })
                return

            result = connect_eam_session(endpoint, login_url)
            self._send_json(200, {
                'status': 'connected' if result['opened'] else 'failed',
                'opened': result['opened'],
                'url': result['url'],
                'errors': result['errors'],
            })
        elif route == '/disconnect':
            # Cancel the EAM connection: close the EAM tabs and clear the
            # EAM/SSO cookies so the next connect needs a fresh sign-in.
            content_length = int(self.headers.get('Content-Length', 0) or 0)
            body = self.rfile.read(content_length).decode('utf-8') if content_length else ''
            try:
                params = json.loads(body) if body.strip() else {}
            except json.JSONDecodeError:
                params = {}

            endpoint = (params.get('cdpEndpoint') or '').strip() or DEFAULT_CDP_ENDPOINT
            base_url = (params.get('baseUrl') or '').strip() or DEFAULT_EAM_BASE_URL

            reachable, detail = check_cdp(endpoint)
            if not reachable:
                self._send_json(503, {
                    'status': 'failed',
                    'error': f'CDP unreachable: {detail}',
                })
                return

            result = disconnect_eam_session(endpoint, base_url)
            signed_in, session_detail, has_session = check_eam_session(endpoint, base_url)
            self._send_json(200, {
                'status': 'disconnected',
                'closedTabs': result['closedTabs'],
                'cookiesCleared': result['cookiesCleared'],
                'errors': result['errors'],
                'signedIn': signed_in,
                'detail': session_detail,
            })
        elif route == '/navigate':
            # Navigate the signed-in Chrome to an EAM screen by SYSTEM_FUNCTION_NAME code.
            # This reuses the browser session established on the Import & Data page,
            # so the screen opens inside the container's Chrome instead of the user's
            # own browser.
            content_length = int(self.headers.get('Content-Length', 0) or 0)
            body = self.rfile.read(content_length).decode('utf-8') if content_length else ''
            try:
                params = json.loads(body) if body.strip() else {}
            except json.JSONDecodeError:
                params = {}

            endpoint = (params.get('cdpEndpoint') or '').strip() or DEFAULT_CDP_ENDPOINT
            code = (params.get('code') or '').strip().upper()
            eamid = (params.get('eamid') or '').strip() or None
            environment = (params.get('environment') or '').strip() or 'TST'
            base_url = (params.get('baseUrl') or '').strip() or DEFAULT_EAM_BASE_URL

            if not code:
                self._send_json(400, {'error': 'code is required'})
                return

            reachable, detail = check_cdp(endpoint)
            if not reachable:
                self._send_json(503, {
                    'status': 'failed',
                    'error': f'CDP unreachable: {detail}',
                })
                return

            result = navigate_to_screen(endpoint, code, eamid=eamid,
                                        environment=environment, base_url=base_url)
            status = 'ok' if result['ok'] else 'failed'
            self._send_json(200, {
                'status': status,
                'code': result['code'],
                'url': result['url'],
                'errors': result['errors'],
            })
        elif route == '/record/start':
            # Begin a live recording session.  The shared RECORDER_ENGINE owns
            # the session -> recording mapping.
            if RECORDER_ENGINE is None:
                self._send_json(503, {'error': 'Recorder engine not available'})
                return
            params = self._read_json_body()
            if params is None:
                self._send_json(400, {'error': 'Invalid JSON'})
                return
            name = (params.get('name') or '').strip()
            if not name:
                self._send_json(400, {'error': 'name is required'})
                return
            session_info = RECORDER_ENGINE.start_recording(
                base_url=params.get('base_url', DEFAULT_EAM_BASE_URL),
                environment=params.get('environment', DEFAULT_ENVIRONMENT),
                tenant=params.get('tenant'),
                name=name,
                description=params.get('description', ''),
                cdp_endpoint=params.get('cdp_endpoint'),
            )
            session_id = session_info['session_id']
            with SESSIONS_LOCK:
                RECORDING_SESSIONS.add(session_id)
            self._send_json(200, {'session_id': session_id, 'status': 'started'})
        elif route == '/record/stop':
            # Finalize and save the live recording.  stop_recording persists
            # the recording JSON to RECORDING_DIR/{id}.json automatically.
            if RECORDER_ENGINE is None:
                self._send_json(503, {'error': 'Recorder engine not available'})
                return
            params = self._read_json_body()
            if params is None:
                self._send_json(400, {'error': 'Invalid JSON'})
                return
            session_id = (params.get('session_id') or '').strip()
            if not session_id:
                self._send_json(400, {'error': 'session_id is required'})
                return
            try:
                recording = RECORDER_ENGINE.stop_recording(session_id)
            except KeyError:
                self._send_json(404, {'error': f'No active recording session: {session_id}'})
                return
            with SESSIONS_LOCK:
                RECORDING_SESSIONS.discard(session_id)
            self._send_json(200, recording)
        elif route == '/record/step':
            # Add one step to a live recording session.
            if RECORDER_ENGINE is None:
                self._send_json(503, {'error': 'Recorder engine not available'})
                return
            params = self._read_json_body()
            if params is None:
                self._send_json(400, {'error': 'Invalid JSON'})
                return
            session_id = (params.get('session_id') or '').strip()
            if not session_id:
                self._send_json(400, {'error': 'session_id is required'})
                return
            step = {k: v for k, v in params.items()
                    if k != 'session_id' and v is not None}
            try:
                RECORDER_ENGINE.add_step(session_id, step)
            except KeyError:
                self._send_json(404, {'error': f'No active recording session: {session_id}'})
                return
            except ValueError as exc:
                self._send_json(400, {'error': str(exc)})
                return
            self._send_json(200, {'status': 'added'})
        elif _recording_run_route(route) is not None:
            # Execute a saved recording against a browser in a background thread.
            if RECORDER_ENGINE is None:
                self._send_json(503, {'error': 'Recorder engine not available'})
                return
            recording_id = _recording_run_route(route)
            params = self._read_json_body()
            if params is None:
                self._send_json(400, {'error': 'Invalid JSON'})
                return
            recording = _load_recording(recording_id)
            if recording is None:
                self._send_json(404, {'error': f'Recording not found: {recording_id}'})
                return
            set_recording_run_state(recording_id, status='running',
                                    startedAt=time.time())
            thread = threading.Thread(target=self.run_recording,
                                      args=(recording_id, params), daemon=True)
            thread.start()
            self._send_json(202, {'status': 'started'})
        else:
            self.send_error(404)
    
    def run_export(self, params):
        """Run the export in a separate thread with its own event loop."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.async_export(params))
        except Exception as e:
            print(f"Export FAILED: {type(e).__name__}: {e}", flush=True)
            import traceback
            traceback.print_exc()
            set_export_state(status='failed', error=f'{type(e).__name__}: {e}',
                             finishedAt=time.time())
        finally:
            loop.close()
    
    async def async_export(self, params):
        base_url = params.get('baseUrl', 'https://se2.eam.hxgnsmartcloud.com')
        environment = params.get('environment', DEFAULT_ENVIRONMENT)
        tenant = params.get('tenant')
        include_workorders = params.get('includeWorkOrders', True)
        include_assets = params.get('includeAssets', False)
        output = params.get('output', 'eam_export.xlsx')
        headless = params.get('headless', False)
        use_download = params.get('useDownload', True)
        cdp_endpoint = params.get('cdpEndpoint')
        username = params.get('username')
        password = params.get('password')

        # An empty CDP endpoint from the browser means "use the server default".
        if not cdp_endpoint:
            cdp_endpoint = DEFAULT_CDP_ENDPOINT
        # Fall back to the server's credentials when the browser did not send
        # any (the browser deliberately never sends secrets).
        username = username or os.environ.get('EAM_USERNAME')
        password = password or os.environ.get('EAM_PASSWORD')

        # Resolve the environment (TST / PRD) up front so an invalid
        # environment fails fast with a clear message.
        try:
            env_config = get_environment_config(
                environment=environment, tenant=tenant, base_url=base_url)
        except ValueError as exc:
            set_export_state(status='failed', error=str(exc), finishedAt=time.time())
            print(f"Export FAILED: {exc}", flush=True)
            return

        # Resolve every output path against EXPORT_DIR up front so the file
        # the browser downloads is the same file we just wrote, regardless of
        # the server's working directory.
        output_path = Path(output)
        if not output_path.is_absolute():
            output_path = EXPORT_DIR / output_path
        output = str(output_path)

        print(f"Starting export: environment={env_config['environment']} "
              f"tenant={env_config['tenant']} "
              f"workorders={include_workorders}, assets={include_assets}")

        async with EAMExporter(base_url, headless=headless, cdp_endpoint=cdp_endpoint,
                               environment=env_config['environment'],
                               tenant=env_config['tenant']) as exporter:
            # Give the exporter the credentials so it can recover an expired
            # EAM session by itself.
            exporter.username = username
            exporter.password = password

            # Reuse an existing EAM session when there is one; otherwise sign
            # in through SSO.  This works for both a locally launched browser
            # and the shared Chrome container used by Docker Compose.
            signed_in = await exporter.ensure_signed_in(username, password)
            if not signed_in:
                set_export_state(status='failed',
                                 error='No EAM session and no credentials - sign in to EAM first',
                                 finishedAt=time.time())
                return

            work_orders = []
            assets = []

            if include_workorders:
                if use_download:
                    wo_output = str(output_path.with_name(output_path.stem + '_workorders.xlsx'))
                    await exporter.export_work_orders_via_download(wo_output)
                    # Read the downloaded file, mapping EAM headers to internal keys
                    from eam_export import read_eam_xlsx, EAM_WO_HEADER_MAP, WorkOrderRecord
                    work_orders = read_eam_xlsx(
                        wo_output, EAM_WO_HEADER_MAP,
                        known_fields=set(WorkOrderRecord().__annotations__))
                    print(f"Read {len(work_orders)} work orders from {wo_output}")
                else:
                    work_orders = await exporter.export_work_orders(0)

            if include_assets:
                if use_download:
                    asset_output = str(output_path.with_name(output_path.stem + '_assets.xlsx'))
                    await exporter.export_assets_via_download(asset_output)
                    from eam_export import read_eam_xlsx, EAM_ASSET_HEADER_MAP, AssetRecord
                    assets = read_eam_xlsx(
                        asset_output, EAM_ASSET_HEADER_MAP,
                        known_fields=set(AssetRecord().__annotations__))
                    print(f"Read {len(assets)} assets from {asset_output}")
                else:
                    assets = await exporter.export_assets(0)

            # Write combined XLSX
            from eam_export import write_xlsx
            write_xlsx(work_orders, assets, output)
            print(f"Export complete: {output}")

            set_export_state(
                status='done',
                output=str(output_path),
                fileName=output_path.name,
                workOrderCount=len(work_orders),
                assetCount=len(assets),
                environment=env_config['environment'],
                tenant=env_config['tenant'],
                finishedAt=time.time(),
            )
            print(f"Export ready for download: {output_path}", flush=True)

    def run_ipm_change(self, job_id, input_path, output_path, cdp_endpoint,
                       environment, tenant, username, password):
        """Run an IPM change batch in a separate thread with its own event loop."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.async_ipm_change(
                job_id, input_path, output_path, cdp_endpoint,
                environment, tenant, username, password))
        except Exception as e:
            print(f"IPM change FAILED: {type(e).__name__}: {e}", flush=True)
            import traceback
            traceback.print_exc()
            set_ipm_state(status='failed', error=f'{type(e).__name__}: {e}',
                          finishedAt=time.time(), job_id=job_id)
        finally:
            loop.close()

    async def async_ipm_change(self, job_id, input_path, output_path, cdp_endpoint,
                               environment, tenant, username, password):
        """Process a batch of IPM changes over CDP and write a result XLSX.

        Delegates to process_ipm_changes (imported from eam_export.py), which
        drives the browser automation: open each asset record, switch to the
        IPM Schedules tab, edit the matching grid row, save.  Results are
        written to output_path by process_ipm_changes itself.
        """
        print(f"Starting IPM change job {job_id}: environment={environment} "
              f"tenant={tenant} input={input_path}")
        try:
            result = await process_ipm_changes(
                input_path, output_path,
                cdp_endpoint=cdp_endpoint,
                environment=environment,
                tenant=tenant,
                username=username,
                password=password,
            )
        except Exception as e:
            set_ipm_state(status='failed', error=f'{type(e).__name__}: {e}',
                          finishedAt=time.time(), job_id=job_id)
            print(f"IPM change job {job_id} FAILED: {e}", flush=True)
            return

        total = int(result.get('total', 0) or 0)
        done = int(result.get('done', 0) or 0)
        set_ipm_state(
            status='done',
            output=str(output_path),
            fileName=Path(output_path).name,
            job_id=job_id,
            done=done,
            total=total,
            environment=environment,
            tenant=tenant,
            finishedAt=time.time(),
        )
        print(f"IPM change job {job_id} complete: {done}/{total} -> {output_path}", flush=True)

    def do_DELETE(self):
        route = urlparse(self.path).path
        recording_id = _recording_id_from_route(route)
        if recording_id is None:
            self.send_error(404)
            return
        path = _recording_path(recording_id)
        if not path.exists():
            self._send_json(404, {'error': f'Recording not found: {recording_id}'})
            return
        path.unlink()
        self._send_json(200, {'status': 'deleted'})

    def run_recording(self, recording_id, params):
        """Run a recording in a separate thread using the shared engine."""
        if RECORDER_ENGINE is None:
            set_recording_run_state(recording_id, status='failed',
                                    error='Recorder engine not available',
                                    finishedAt=time.time())
            return

        recording = _load_recording(recording_id)
        if recording is None:
            set_recording_run_state(recording_id, status='failed',
                                    error=f'Recording not found: {recording_id}',
                                    finishedAt=time.time())
            return

        environment = recording.get('environment', DEFAULT_ENVIRONMENT)
        tenant = recording.get('tenant')

        set_recording_run_state(recording_id, status='running',
                                error=None, startedAt=time.time(),
                                finishedAt=None, environment=environment,
                                tenant=tenant)

        try:
            result = RECORDER_ENGINE.run_recording_sync(
                recording_id,
                cdp_endpoint=params.get('cdp_endpoint'),
                headless=params.get('headless', False),
                username=params.get('username') or os.environ.get('EAM_USERNAME'),
                password=params.get('password') or os.environ.get('EAM_PASSWORD'),
            )
            if result.get('status') == 'done':
                set_recording_run_state(recording_id, status='done',
                                        finishedAt=time.time())
            else:
                set_recording_run_state(recording_id, status='failed',
                                        error=result.get('error', 'unknown error'),
                                        finishedAt=time.time())
        except Exception as e:
            print(f"Recording run FAILED: {type(e).__name__}: {e}", flush=True)
            import traceback
            traceback.print_exc()
            set_recording_run_state(recording_id, status='failed',
                                    error=f'{type(e).__name__}: {e}',
                                    finishedAt=time.time())


def run_server(port=8765, host='0.0.0.0'):
    # A threading server is required: /disconnect talks to Chrome over CDP,
    # which can take a moment, and a single-threaded server would block the
    # monitor's status polling while that happens.
    server = ThreadingHTTPServer((host, port), EAMExportHandler)
    server.daemon_threads = True
    print(f"EAM Export Server running on http://{host}:{port}")
    print(f"Default CDP endpoint: {DEFAULT_CDP_ENDPOINT}")
    print("Routes added/changed for IPM changes:")
    print("  POST /export  - now accepts action='ipm_change': writes the input XLSX")
    print("                  under EXPORT_DIR/ipm_changes/<job_id>_input.xlsx and runs")
    print("                  process_ipm_changes in a background thread; returns")
    print("                  {'status': 'started', 'job_id': job_id}")
    print("  GET  /status  - returns IPM_JOB_STATE while a job is running/done/failed,")
    print("                  otherwise EXPORT_STATE (both now carry done/total)")
    print("  GET  /download - serves the finished export XLSX, falling back to the")
    print("                  finished IPM change result file")
    print("POST to /disconnect to end the EAM session")
    print("Example:")
    print('  curl -X POST http://localhost:8765/export \\')
    print('    -H "Content-Type: application/json" \\')
    print('    -d \'{"baseUrl": "https://se2.eam.hxgnsmartcloud.com", "includeWorkOrders": true, "output": "eam_export.xlsx"}\'')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.shutdown()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='EAM Export HTTP Server')
    parser.add_argument('--port', type=int, default=8765, help='Port to listen on')
    parser.add_argument('--host', default='0.0.0.0',
                        help='Interface to bind (0.0.0.0 for containers)')
    args = parser.parse_args()
    run_server(args.port, args.host)