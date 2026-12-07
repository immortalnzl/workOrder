#!/usr/bin/env python3
"""
Recording Service - Recording functions for the EAM server.

Extracted from eam_server.py to separate concerns.
"""

import asyncio
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Optional, Dict, Any, List

# Try to import RecorderEngine, but don't fail if it's not available
try:
    from browser_automation.recorder import RecorderEngine
except ImportError:
    RecorderEngine = None

# Directory where finished exports are written. In Docker this is a mounted
# volume so the XLSX survives a restart of the container.
BASE_DIR = Path(__file__).parent.resolve()
EXPORT_DIR = Path(os.environ.get('EXPORT_DIR', str(BASE_DIR))).resolve()
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

# Recordings are stored as JSON files next to the exports: EXPORT_DIR/recordings
RECORDING_DIR = EXPORT_DIR / 'recordings'
RECORDING_DIR.mkdir(parents=True, exist_ok=True)

# One shared engine manages all live recording sessions and persisted
# recordings. It may be None if recorder.py is absent, in which case the
# recording endpoints return 503.
if RecorderEngine is not None:
    RECORDER_ENGINE = RecorderEngine(storage_dir=RECORDING_DIR)
else:
    RECORDER_ENGINE = None


# Live recording session ids tracked by this server. The RecorderEngine
# itself owns the session -> recording mapping (start_recording/stop_recording);
# this set just lets the server know which sessions are currently active.
RECORDING_SESSIONS = set()
SESSIONS_LOCK = threading.Lock()

# Recording run state: recording_id -> state dict (mirrors EXPORT_STATE).
# status: idle | running | done | failed
RECORDING_RUN_STATE = {}
RUN_STATE_LOCK = threading.Lock()

# TTL for recording run state entries (24 hours)
_RECORDING_RUN_STATE_TTL = 24 * 60 * 60
# Max entries to keep before aggressive cleanup
_RECORDING_RUN_STATE_MAX_ENTRIES = 100


def _recording_path(recording_id: str) -> Path:
    return RECORDING_DIR / f"{recording_id}.json"


def _save_recording(recording: Dict[str, Any]) -> Path:
    path = _recording_path(recording['id'])
    path.write_text(json.dumps(recording, indent=2))
    return path


def _load_recording(recording_id: str) -> Optional[Dict[str, Any]]:
    path = _recording_path(recording_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _list_recordings() -> List[Dict[str, Any]]:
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


def set_recording_run_state(recording_id: str, **kwargs) -> None:
    with RUN_STATE_LOCK:
        state = RECORDING_RUN_STATE.setdefault(recording_id, {
            'status': 'idle',
            'error': None,
            'startedAt': None,
            'finishedAt': None,
        })
        state.update(kwargs)
        # Prune stale entries on each addition to prevent unbounded growth
        _prune_recording_run_state()


def get_recording_run_state(recording_id: str) -> Optional[Dict[str, Any]]:
    """Get the recording run state for a recording ID."""
    with RUN_STATE_LOCK:
        state = RECORDING_RUN_STATE.get(recording_id)
        return dict(state) if state else None


def _recording_id_from_route(route: str) -> Optional[str]:
    parts = [p for p in route.split('/') if p]
    if len(parts) == 2 and parts[0] == 'recordings':
        return parts[1]
    return None


def _recording_run_route(route: str) -> Optional[str]:
    parts = [p for p in route.split('/') if p]
    if len(parts) == 3 and parts[0] == 'recordings' and parts[2] == 'run':
        return parts[1]
    return None


def _prune_recording_run_state() -> int:
    """Remove stale entries from RECORDING_RUN_STATE.

    Removes entries older than _RECORDING_RUN_STATE_TTL seconds,
    and if still over _RECORDING_RUN_STATE_MAX_ENTRIES, removes
    the oldest finished entries first.

    Returns the number of entries removed.
    """
    now = time.time()
    removed = 0
    with RUN_STATE_LOCK:
        # First pass: remove expired entries
        expired_ids = [
            rid for rid, state in RECORDING_RUN_STATE.items()
            if (state.get('finishedAt') and now - state['finishedAt'] > _RECORDING_RUN_STATE_TTL)
        ]
        for rid in expired_ids:
            RECORDING_RUN_STATE.pop(rid, None)
            removed += 1

        # Second pass: if still over limit, remove oldest finished entries
        if len(RECORDING_RUN_STATE) > _RECORDING_RUN_STATE_MAX_ENTRIES:
            # Sort by finishedAt (oldest first), prefer finished over running
            sorted_ids = sorted(
                RECORDING_RUN_STATE.keys(),
                key=lambda rid: (
                    RECORDING_RUN_STATE[rid].get('status') == 'running',
                    RECORDING_RUN_STATE[rid].get('finishedAt') or float('inf')
                )
            )
            to_remove = len(RECORDING_RUN_STATE) - _RECORDING_RUN_STATE_MAX_ENTRIES
            for rid in sorted_ids[:to_remove]:
                RECORDING_RUN_STATE.pop(rid, None)
                removed += 1
    return removed


def _start_recording_state_cleanup_task():
    """Start a background thread that periodically prunes RECORDING_RUN_STATE."""
    def cleanup_loop():
        while True:
            time.sleep(3600)  # Run every hour
            try:
                removed = _prune_recording_run_state()
                if removed:
                    print(f"Pruned {removed} stale recording run state entries", flush=True)
            except Exception as e:
                print(f"Recording state cleanup error: {e}", flush=True)

    thread = threading.Thread(target=cleanup_loop, daemon=True, name="recording-state-cleanup")
    thread.start()


async def run_recording_async(
    recording_id: str,
    params: Dict[str, Any],
    shutdown_event: Optional[threading.Event] = None
) -> Dict[str, Any]:
    """Run a recording asynchronously using the shared engine.

    This is the async version of run_recording for use in async contexts.
    """
    if RECORDER_ENGINE is None:
        return {
            'status': 'failed',
            'error': 'Recorder engine not available',
        }

    recording = _load_recording(recording_id)
    if recording is None:
        return {
            'status': 'failed',
            'error': f'Recording not found: {recording_id}',
        }

    environment = recording.get('environment', 'TST')
    tenant = recording.get('tenant')

    set_recording_run_state(recording_id, status='running',
                            error=None, startedAt=time.time(),
                            finishedAt=None, environment=environment,
                            tenant=tenant)

    # Check shutdown before running
    if shutdown_event and shutdown_event.is_set():
        set_recording_run_state(recording_id, status='failed',
                                error='Cancelled: server shutting down',
                                finishedAt=time.time())
        return {'status': 'failed', 'error': 'Cancelled: server shutting down'}

    try:
        result = await RECORDER_ENGINE.run_recording(
            recording_id,
            cdp_endpoint=params.get('cdp_endpoint'),
            headless=params.get('headless', False),
            username=params.get('username') or os.environ.get('EAM_USERNAME'),
            password=params.get('password') or os.environ.get('EAM_PASSWORD'),
        )
        # Check shutdown after recording completes
        if shutdown_event and shutdown_event.is_set():
            set_recording_run_state(recording_id, status='failed',
                                    error='Cancelled: server shutting down',
                                    finishedAt=time.time())
            return {'status': 'failed', 'error': 'Cancelled: server shutting down'}
        if result.get('status') == 'done':
            set_recording_run_state(recording_id, status='done',
                                    finishedAt=time.time())
        else:
            set_recording_run_state(recording_id, status='failed',
                                    error=result.get('error', 'unknown error'),
                                    finishedAt=time.time())
        return result
    except Exception as e:
        if shutdown_event and shutdown_event.is_set():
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
        return {
            'status': 'failed',
            'error': f'{type(e).__name__}: {e}',
        }


import asyncio
import os

# Synchronous wrapper for backward compatibility
def run_recording(recording_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Run a recording in a synchronous context (uses asyncio.run)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(run_recording_async(recording_id, params))
    raise RuntimeError(
        "run_recording cannot be used while an event loop is running; "
        "await run_recording_async() instead")