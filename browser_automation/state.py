#!/usr/bin/env python3
"""
StateManager - Thread-safe state management for export and IPM job state.

Extracted from eam_server.py to separate concerns.
"""

import threading
import time
from typing import Optional


class StateManager:
    """Thread-safe state manager for export and IPM job state.

    Uses RLock to allow nested locking (e.g., a method that reads state
    can call another method that also reads state without deadlocking).
    All state reads/writes must hold the lock for the entire operation.
    """

    def __init__(self):
        self._export_state = {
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
            'environment': 'TST',
            'tenant': None,
        }
        self._ipm_state = {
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
        # Use RLock for nested access support
        self._export_lock = threading.RLock()
        self._ipm_lock = threading.RLock()

    # Export state methods
    def get_export_state(self):
        """Get a copy of the export state (thread-safe)."""
        with self._export_lock:
            return dict(self._export_state)

    def set_export_state(self, **kwargs):
        """Update export state (thread-safe)."""
        with self._export_lock:
            self._export_state.update(kwargs)

    def update_export_state(self, **kwargs):
        """Update export state and return the new state (thread-safe)."""
        with self._export_lock:
            self._export_state.update(kwargs)
            return dict(self._export_state)

    def get_export_status(self):
        """Get just the export status (thread-safe)."""
        with self._export_lock:
            return self._export_state.get('status')

    # IPM state methods
    def get_ipm_state(self):
        """Get a copy of the IPM job state (thread-safe)."""
        with self._ipm_lock:
            return dict(self._ipm_state)

    def set_ipm_state(self, **kwargs):
        """Update IPM job state (thread-safe)."""
        with self._ipm_lock:
            self._ipm_state.update(kwargs)

    def update_ipm_state(self, **kwargs):
        """Update IPM job state and return the new state (thread-safe)."""
        with self._ipm_lock:
            self._ipm_state.update(kwargs)
            return dict(self._ipm_state)

    def get_ipm_status(self):
        """Get just the IPM job status (thread-safe)."""
        with self._ipm_lock:
            return self._ipm_state.get('status')

    # Combined status check for /status endpoint - performs check INSIDE the lock
    def get_status_for_polling(self):
        """Get the appropriate state for polling.

        Returns IPM state if a job is running/done/failed, otherwise export state.
        The status check is performed INSIDE the lock to avoid TOCTOU.
        """
        # Check IPM state first
        with self._ipm_lock:
            ipm_status = self._ipm_state.get('status')
            if ipm_status in ('running', 'done', 'failed'):
                return dict(self._ipm_state)

        # Fall back to export state
        with self._export_lock:
            return dict(self._export_state)

    # Download state - check both states atomically where needed
    def get_download_state(self):
        """Get the state for download endpoint.

        Returns (output, fileName, status) for the completed job,
        preferring export state then IPM state. All checks inside locks.
        """
        with self._export_lock:
            exp_status = self._export_state.get('status')
            if exp_status == 'done':
                return (
                    self._export_state.get('output'),
                    self._export_state.get('fileName'),
                    exp_status
                )

        with self._ipm_lock:
            ipm_status = self._ipm_state.get('status')
            if ipm_status == 'done':
                return (
                    self._ipm_state.get('output'),
                    self._ipm_state.get('fileName'),
                    ipm_status
                )

        return (None, None, None)


# Global state manager instance
STATE_MANAGER = StateManager()

# Backward-compatible helpers (for existing code that calls set_export_state/set_ipm_state)
def set_export_state(**kwargs):
    STATE_MANAGER.set_export_state(**kwargs)


def set_ipm_state(**kwargs):
    STATE_MANAGER.set_ipm_state(**kwargs)