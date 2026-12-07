#!/usr/bin/env python3
"""
Main HTTP Server - EAM Export Server with all endpoints.

Extracted from eam_server.py to separate concerns.
"""

import json
import os
import signal
import threading
import time
import uuid
import concurrent.futures
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from typing import Optional, Dict, Any, List

# Import from our new modules
from browser_automation.state import STATE_MANAGER, set_export_state, set_ipm_state
from browser_automation.pool import get_connection_pool, close_connection_pool, CDPConnectionTimeout
from browser_automation.browser_service import (
    check_cdp, check_eam_session, connect_eam_session, disconnect_eam_session,
    navigate_to_screen, read_eam_session_id,
    DEFAULT_CDP_ENDPOINT, DEFAULT_EAM_BASE_URL,
)
from browser_automation.recording_service import (
    RECORDER_ENGINE, RECORDING_SESSIONS, SESSIONS_LOCK,
    _list_recordings, _load_recording, _save_recording, _recording_path,
    _recording_id_from_route, _recording_run_route, set_recording_run_state,
    run_recording_async, _start_recording_state_cleanup_task,
)
from browser_automation.ipm_service import _write_ipm_input, process_ipm_changes_async
from browser_automation.export_service import async_export
from browser_automation.eam_locators import (
    EAM_ENVIRONMENTS, DEFAULT_ENVIRONMENT, get_environment_config,
)
from browser_automation.headers import get_headers_json

# Lazy import for EAMExporter and process_ipm_changes - only import when playwright is available
try:
    from browser_automation.eam_export import EAMExporter, process_ipm_changes
except (ImportError, SystemExit):
    EAMExporter = None
    process_ipm_changes = None

# IPM change input/result spreadsheets live under EXPORT_DIR/ipm_changes.
BASE_DIR = Path(__file__).parent.resolve()
EXPORT_DIR = Path(os.environ.get('EXPORT_DIR', str(BASE_DIR))).resolve()
IPM_CHANGE_DIR = EXPORT_DIR / 'ipm_changes'
IPM_CHANGE_DIR.mkdir(parents=True, exist_ok=True)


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
            # finished (running/done/failed), otherwise the export state. This
            # keeps one polling URL for both features; the IPM state carries
            # done/total for the monitor's progress bar.
            # The status check is performed INSIDE the lock to avoid TOCTOU.
            state = STATE_MANAGER.get_status_for_polling()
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
                # "Reachable" only means Chrome is up. The badge should say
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

        if route == '/session-eamid':
            # Report the eamid (EAM session id) held by the signed-in browser
            # session, read from the session's localStorage with a URL
            # parameter fallback. Query params: endpoint, baseUrl (both
            # optional - the server defaults are used when omitted).
            qs = parse_qs(urlparse(self.path).query)
            endpoint = (qs.get('endpoint', [''])[0] or '').strip() or DEFAULT_CDP_ENDPOINT
            base_url = (qs.get('baseUrl', [''])[0] or '').strip() or DEFAULT_EAM_BASE_URL

            reachable, detail = check_cdp(endpoint)
            if not reachable:
                self._send_json(503, {
                    'status': 'failed',
                    'error': f'CDP unreachable: {detail}',
                })
                return

            result = read_eam_session_id(endpoint, base_url)
            self._send_json(200, {
                'status': 'ok' if result['eamid'] else 'not_found',
                'eamid': result['eamid'],
                'source': result['source'],
                'detail': result['detail'],
                'errors': result['errors'],
                'storageKeys': result.get('storageKeys', []),
            })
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

        if route == '/headers':
            # Return the canonical header maps for EAM export columns.
            # Used by the Work Order Monitor to build its HEADER_MAP dynamically.
            self._send_json(200, get_headers_json())
            return

        if route == '/download':
            # Use StateManager to get download state atomically
            output, file_name, status = STATE_MANAGER.get_download_state()
            if status != 'done' or not output:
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
                # Mode: "edit" or "delete_create" (default)
                mode = (params.get('mode') or 'delete_create').strip()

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
                _submit_task(self.run_ipm_change,
                    job_id, str(input_path), str(output_path), cdp_endpoint,
                    environment, tenant, username, password, mode)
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
            _submit_task(self.run_export, params)

            self.send_response(202)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({'status': 'started', 'message': 'Export started in background'}).encode())
        elif route == '/connect':
            # Point the browser at the EAM login page. After a disconnect the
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
            # Begin a live recording session. The shared RECORDER_ENGINE owns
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
            # Finalize and save the live recording. stop_recording persists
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
            _submit_task(self.run_recording, recording_id, params)
            self._send_json(202, {'status': 'started'})
        else:
            self.send_error(404)

    def run_export(self, params):
        """Run the export in a separate thread with its own event loop."""
        # Check shutdown flag before starting
        if _shutdown_event.is_set():
            set_export_state(status='failed', error='Server shutting down',
                             finishedAt=time.time())
            return
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(async_export(params, _shutdown_event))
            # Update state with result
            if result['status'] == 'done':
                set_export_state(
                    status='done',
                    output=result['output'],
                    fileName=result['fileName'],
                    workOrderCount=result['workOrderCount'],
                    assetCount=result['assetCount'],
                    environment=result['environment'],
                    tenant=result['tenant'],
                    finishedAt=time.time(),
                )
            else:
                set_export_state(status='failed', error=result.get('error', 'Unknown error'),
                                 finishedAt=time.time())
        except Exception as e:
            if _shutdown_event.is_set():
                set_export_state(status='failed', error='Cancelled: server shutting down',
                                 finishedAt=time.time())
            else:
                print(f"Export FAILED: {type(e).__name__}: {e}", flush=True)
                import traceback
                traceback.print_exc()
                set_export_state(status='failed', error=f'{type(e).__name__}: {e}',
                                 finishedAt=time.time())
        finally:
            loop.close()

    def run_ipm_change(self, job_id, input_path, output_path, cdp_endpoint,
                       environment, tenant, username, password, mode="delete_create"):
        """Run an IPM change batch in a separate thread with its own event loop."""
        # Check shutdown flag before starting
        if _shutdown_event.is_set():
            set_ipm_state(status='failed', error='Cancelled: server shutting down',
                          finishedAt=time.time(), job_id=job_id)
            return
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(process_ipm_changes_async(
                job_id, input_path, output_path, cdp_endpoint,
                environment, tenant, username, password, _shutdown_event, mode))
            # Update state with result
            if result['status'] == 'done':
                set_ipm_state(
                    status='done',
                    output=result['output'],
                    fileName=result['fileName'],
                    job_id=job_id,
                    done=result['done'],
                    total=result['total'],
                    environment=result['environment'],
                    tenant=result['tenant'],
                    finishedAt=time.time(),
                )
            else:
                set_ipm_state(status='failed', error=result.get('error', 'Unknown error'),
                              finishedAt=time.time(), job_id=job_id)
        except Exception as e:
            if _shutdown_event.is_set():
                set_ipm_state(status='failed', error='Cancelled: server shutting down',
                              finishedAt=time.time(), job_id=job_id)
            else:
                print(f"IPM change FAILED: {type(e).__name__}: {e}", flush=True)
                import traceback
                traceback.print_exc()
                set_ipm_state(status='failed', error=f'{type(e).__name__}: {e}',
                              finishedAt=time.time(), job_id=job_id)
        finally:
            loop.close()

    def run_recording(self, recording_id, params):
        """Run a recording in a separate thread using the shared engine."""
        # Check shutdown flag before starting
        if _shutdown_event.is_set():
            set_recording_run_state(recording_id, status='failed',
                                    error='Cancelled: server shutting down',
                                    finishedAt=time.time())
            return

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

        # Check shutdown before running
        if _shutdown_event.is_set():
            set_recording_run_state(recording_id, status='failed',
                                    error='Cancelled: server shutting down',
                                    finishedAt=time.time())
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(run_recording_async(
                recording_id, params, _shutdown_event))
            if result.get('status') == 'done':
                set_recording_run_state(recording_id, status='done',
                                        finishedAt=time.time())
            else:
                set_recording_run_state(recording_id, status='failed',
                                        error=result.get('error', 'unknown error'),
                                        finishedAt=time.time())
        except Exception as e:
            if _shutdown_event.is_set():
                set_recording_run_state(recording_id, status='failed',
                                        error='Cancelled: server shutting down',
                                        finishedAt=time.time())
            else:
                print(f"Recording run FAILED: {type(e).__name__}: {e}", flush=True)
                import traceback
                traceback.print_exc()
                set_recording_run_state(recording_id, status='failed',
                                        error=f'{type(e).__name__}: {e}',
                                        finishedAt=time.time())
        finally:
            loop.close()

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


# Global shutdown coordination
_shutdown_event = threading.Event()
_executor: ThreadPoolExecutor | None = None
_active_futures: List[concurrent.futures.Future] = []
_futures_lock = threading.Lock()
_server_instance: Optional[ThreadingHTTPServer] = None


def _signal_handler(signum, frame):
    """Handle SIGTERM/SIGINT by initiating graceful shutdown."""
    signal_name = signal.Signals(signum).name
    print(f"\nReceived {signal_name}, initiating graceful shutdown...")
    _shutdown_event.set()
    if _server_instance:
        _server_instance.shutdown()
    # Close the Playwright connection pool
    import asyncio
    try:
        asyncio.run(close_connection_pool())
    except Exception:
        pass


def _register_signal_handlers():
    """Register signal handlers for graceful shutdown."""
    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)


def _get_executor() -> ThreadPoolExecutor:
    """Get or create the bounded thread pool executor."""
    global _executor
    if _executor is None or _executor._shutdown:
        # Bounded pool: max 4 workers to limit concurrent browser automations
        _executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="eam-worker")
    return _executor


def _submit_task(fn, *args, **kwargs) -> concurrent.futures.Future:
    """Submit a task to the executor and track it for graceful shutdown."""
    executor = _get_executor()
    future = executor.submit(fn, *args, **kwargs)
    with _futures_lock:
        _active_futures.append(future)
    # Clean up completed futures
    def _cleanup(fut):
        with _futures_lock:
            if fut in _active_futures:
                _active_futures.remove(fut)
    future.add_done_callback(_cleanup)
    return future


def _wait_for_active_tasks(timeout: float = 30.0) -> bool:
    """Wait for all active tasks to complete, with timeout.

    Returns True if all tasks completed, False if timeout expired.
    """
    deadline = time.time() + timeout
    while True:
        with _futures_lock:
            futures = list(_active_futures)
        if not futures:
            return True
        remaining = deadline - time.time()
        if remaining <= 0:
            print(f"Shutdown timeout: {len(futures)} task(s) still running", flush=True)
            return False
        # Wait on each future with a short timeout so we can re-check
        for fut in futures:
            try:
                fut.result(timeout=min(1.0, remaining))
            except concurrent.futures.TimeoutError:
                pass
            except Exception:
                # Task failed - it's done, will be cleaned up by callback
                pass


def _shutdown_executor():
    """Shutdown the thread pool executor gracefully."""
    global _executor
    if _executor and not _executor._shutdown:
        _executor.shutdown(wait=True, cancel_futures=True)
        _executor = None


def run_server(port=8765, host='0.0.0.0'):
    # A threading server is required: /disconnect talks to Chrome over CDP,
    # which can take a moment, and a single-threaded server would block the
    # monitor's status polling while that happens.
    global _server_instance
    server = ThreadingHTTPServer((host, port), EAMExportHandler)
    server.daemon_threads = False  # Allow graceful shutdown to join worker threads
    _server_instance = server
    _register_signal_handlers()
    _start_recording_state_cleanup_task()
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
    finally:
        # Graceful shutdown: wait for active export/IPM/recording tasks
        print("Waiting for active tasks to complete (timeout 30s)...")
        _wait_for_active_tasks(timeout=30.0)
        _shutdown_executor()
        # Close the Playwright connection pool
        import asyncio
        asyncio.run(close_connection_pool())
        print("Server shutdown complete.")


import asyncio