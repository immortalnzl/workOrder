#!/usr/bin/env python3
"""
Browser recording engine for the EAM Work Order Monitor.

Records browser interactions as a sequence of named steps, persists each
recording as a JSON file, and can replay the steps against a Playwright
driven browser (either a locally launched Chromium or one attached via CDP).

Recording file format (one ``{recording_id}.json`` per recording):

{
  "id": "rec_20261206_123456",
  "name": "Work Orders Export TST",
  "description": "Records the work orders export workflow",
  "created_at": "2026-12-06T12:34:56Z",
  "updated_at": "2026-12-06T12:34:56Z",
  "environment": "TST",
  "tenant": "QVMKX1703101517_TST",
  "base_url": "https://se2.eam.hxgnsmartcloud.com",
  "steps": [
    {"action": "navigate", "url": "...", "timeout": 30000},
    {"action": "wait_for_selector", "selector": "...", "timeout": 30000},
    {"action": "fill", "selector": "...", "value": "...", "timeout": 10000},
    {"action": "click", "selector": "...", "timeout": 30000},
    {"action": "wait_for_url_contains", "url_contains": "/web/base/common", "timeout": 60000},
    {"action": "wait_for_timeout", "timeout_ms": 8000},
    {"action": "wait_for_download", "timeout": 120000},
  ]
}

Step types (action field):
  navigate          go to url
  wait_for_selector wait for selector to appear
  fill              fill selector with value
  click             click selector (any download it triggers is captured)
  wait_for_url_contains wait until the current URL contains url_contains
  wait_for_timeout  sleep for timeout_ms
  wait_for_download wait for a download to start and save it

Storage: individual JSON files in the recordings directory, which is
``$EXPORT_DIR`` if set, otherwise ``./recordings`` next to this script.

Only Playwright and the standard library are used.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from playwright.async_api import async_playwright, Page
except ImportError:  # pragma: no cover - playwright is a hard dependency
    async_playwright = None  # type: ignore[assignment]
    Page = Any  # type: ignore[misc,assignment]


__all__ = ["RecorderEngine"]

# Microsoft Entra ID hosts that indicate an SSO login page.
MICROSOFT_LOGIN_HOSTS = (
    "login.microsoftonline.com",
    "login.microsoft.com",
    "login.live.com",
    "sts.microsoft.com",
)

# Selectors for the Microsoft SSO login flow.  These mirror the stable
# selectors used by eam_locators.COMMON_LOCATORS but are defined here so
# that recorder.py stays independent of the EAM exporter modules.
SSO_USERNAME_SELECTOR = "input[name='loginfmt']"
SSO_PASSWORD_SELECTOR = "input[name='passwd']"
SSO_NEXT_SELECTOR = "input[type='submit'][value='Next']"
SSO_SIGNIN_SELECTOR = "input[type='submit'][value='Sign in']"
SSO_STAY_SIGNED_IN_SELECTOR = "input[id='idSIButton9']"

VALID_ACTIONS = {
    "navigate",
    "wait_for_selector",
    "fill",
    "click",
    "wait_for_url_contains",
    "wait_for_timeout",
    "wait_for_download",
}

DEFAULT_STEP_TIMEOUT = 30000
STAY_SIGNED_IN_TIMEOUT = 10000


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_recording_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return f"rec_{stamp}_{uuid.uuid4().hex[:6]}"


def _sanitize_filename(name: str) -> str:
    """Make a suggested download filename safe to write to disk."""
    base = os.path.basename(str(name or "download"))
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return base or "download"


class RecorderEngine:
    """Records, stores, loads, deletes and replays browser interactions."""

    def __init__(self, storage_dir: Optional[str] = None):
        if storage_dir is None:
            storage_dir = os.environ.get("EXPORT_DIR") or ""
        if not storage_dir:
            storage_dir = str(Path(__file__).resolve().parent / "recordings")
        self.storage_dir = Path(storage_dir).resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        # Live, in-memory sessions keyed by session id.
        self._sessions: Dict[str, Dict[str, Any]] = {}

    # ------------------------------------------------------------------ #
    # Session lifecycle
    # ------------------------------------------------------------------ #
    def start_recording(self, base_url: str, environment: str, tenant: str,
                        name: str, description: str,
                        cdp_endpoint: Optional[str] = None) -> dict:
        """Start a live recording session.

        The session is held in memory until :meth:`stop_recording` persists
        it to disk, so steps can be appended with :meth:`add_step` in the
        meantime.  ``cdp_endpoint`` is stored on the session and used as the
        default browser connection when the recording is replayed with
        :meth:`run_recording`.
        """
        session_id = _new_recording_id()
        now = _utc_now()
        recording: Dict[str, Any] = {
            "id": session_id,
            "name": name,
            "description": description or "",
            "created_at": now,
            "updated_at": now,
            "environment": environment,
            "tenant": tenant,
            "base_url": base_url,
            "cdp_endpoint": cdp_endpoint,
            "steps": [],
            "status": "live",
        }
        self._sessions[session_id] = recording
        return {
            "session_id": session_id,
            "id": session_id,
            "status": "live",
            "recording": dict(recording),
        }

    def add_step(self, session_id: str, step: dict) -> None:
        """Append a step to a live recording session."""
        if session_id not in self._sessions:
            raise KeyError(f"Unknown recording session {session_id!r}")
        step = dict(step)
        action = step.get("action")
        if action not in VALID_ACTIONS:
            raise ValueError(
                f"Invalid step action {action!r}; expected one of {sorted(VALID_ACTIONS)}"
            )
        step.setdefault("ts", _utc_now())
        self._sessions[session_id]["steps"].append(step)
        self._sessions[session_id]["updated_at"] = _utc_now()

    def stop_recording(self, session_id: str) -> dict:
        """Finalize a live session and save it to disk."""
        if session_id not in self._sessions:
            raise KeyError(f"Unknown recording session {session_id!r}")
        recording = self._sessions.pop(session_id)
        recording["status"] = "saved"
        recording["updated_at"] = _utc_now()
        self._save_recording(recording)
        return dict(recording)

    # ------------------------------------------------------------------ #
    # Storage
    # ------------------------------------------------------------------ #
    def _recording_path(self, recording_id: str) -> Path:
        return self.storage_dir / f"{recording_id}.json"

    def _save_recording(self, recording: Dict[str, Any]) -> None:
        path = self._recording_path(recording["id"])
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(recording, indent=2), encoding="utf-8")
        tmp.replace(path)

    def list_recordings(self) -> List[dict]:
        """List all saved recordings (steps excluded for brevity)."""
        recordings: List[dict] = []
        for path in sorted(self.storage_dir.glob("*.json")):
            try:
                recording = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            steps = recording.get("steps", []) or []
            recordings.append({
                "id": recording.get("id"),
                "name": recording.get("name"),
                "description": recording.get("description"),
                "created_at": recording.get("created_at"),
                "updated_at": recording.get("updated_at"),
                "environment": recording.get("environment"),
                "tenant": recording.get("tenant"),
                "base_url": recording.get("base_url"),
                "status": recording.get("status"),
                "step_count": len(steps),
            })
        recordings.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
        return recordings

    def get_recording(self, recording_id: str) -> Optional[dict]:
        """Load a saved recording by id, or None if it does not exist."""
        path = self._recording_path(recording_id)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def delete_recording(self, recording_id: str) -> bool:
        """Delete a saved recording. Returns True if a file was removed."""
        path = self._recording_path(recording_id)
        if not path.exists():
            return False
        path.unlink()
        return True

    # ------------------------------------------------------------------ #
    # Playwright
    # ------------------------------------------------------------------ #
    @staticmethod
    def _check_playwright() -> None:
        if async_playwright is None:
            raise RuntimeError(
                "Playwright is not installed. Run: "
                "pip install playwright && playwright install chromium"
            )

    async def _connect_browser(self, cdp_endpoint: Optional[str],
                               headless: bool):
        """Launch or connect a browser.

        Returns (playwright, browser, page, owns_browser).  For a CDP
        connection the shared browser is intentionally *not* killed on exit -
        :meth:`_close_browser` only disconnects from it.
        """
        self._check_playwright()
        playwright = await async_playwright().start()
        if cdp_endpoint:
            browser = await playwright.chromium.connect_over_cdp(cdp_endpoint)
            owns_browser = False
        else:
            browser = await playwright.chromium.launch(headless=headless)
            owns_browser = True
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()
        return playwright, browser, page, owns_browser

    @staticmethod
    async def _close_browser(playwright, browser, owns_browser: bool) -> None:
        if browser is not None:
            try:
                # For a locally launched browser this closes it; for a CDP
                # connection this only disconnects, leaving the shared browser
                # (and its signed-in profile) running.
                await browser.close()
            except Exception:
                pass
        if playwright is not None:
            try:
                await playwright.stop()
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    # SSO
    # ------------------------------------------------------------------ #
    @staticmethod
    def _is_sso_url(url: Optional[str]) -> bool:
        lowered = (url or "").lower()
        return any(host in lowered for host in MICROSOFT_LOGIN_HOSTS)

    async def _handle_sso_login(self, page: Page, username: str, password: str,
                                timeout: int) -> None:
        """Sign in through Microsoft Entra ID after landing on an SSO page."""
        await page.wait_for_selector(SSO_USERNAME_SELECTOR, timeout=timeout)
        await page.fill(SSO_USERNAME_SELECTOR, username)
        await page.click(SSO_NEXT_SELECTOR, timeout=timeout)

        await page.wait_for_selector(SSO_PASSWORD_SELECTOR, timeout=timeout)
        await page.fill(SSO_PASSWORD_SELECTOR, password)
        await page.click(SSO_SIGNIN_SELECTOR, timeout=timeout)

        # "Stay signed in?" prompt - tolerated when it does not appear.
        try:
            await page.wait_for_selector(SSO_STAY_SIGNED_IN_SELECTOR,
                                         timeout=STAY_SIGNED_IN_TIMEOUT)
            await page.click(SSO_STAY_SIGNED_IN_SELECTOR, timeout=timeout)
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # Downloads
    # ------------------------------------------------------------------ #
    async def _save_download(self, page: Page, download, download_dir: Path) -> dict:
        """Fetch download bytes through the browser session and persist to disk.

        Uses ``page.request.get(download_url)`` (which reuses the browser's
        authenticated session) instead of ``download.save_as()`` so the file
        can be written to a different filesystem/volume without hitting the
        Docker EXDEV cross-device error.
        """
        download_dir.mkdir(parents=True, exist_ok=True)
        download_url = download.url
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        target = download_dir / f"{stamp}_{_sanitize_filename(download.suggested_filename or 'download')}"
        response = await page.request.get(download_url)
        if response.status != 200:
            raise RuntimeError(
                f"Failed to download {download_url}: HTTP {response.status}"
            )
        body = await response.body()
        target.write_bytes(body)
        return {
            "url": download_url,
            "path": str(target),
            "filename": target.name,
            "size": len(body),
        }

    # ------------------------------------------------------------------ #
    # Step execution
    # ------------------------------------------------------------------ #
    async def _run_step(self, page: Page, step: dict, index: int,
                        username: Optional[str], password: Optional[str],
                        download_dir: Path) -> dict:
        action = step.get("action")
        timeout = int(step.get("timeout", DEFAULT_STEP_TIMEOUT))

        if action == "navigate":
            url = step["url"]
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            # The EAM login page redirects through Microsoft SSO; give the
            # redirect chain a moment to settle before deciding what to do.
            for _ in range(10):
                current = page.url or ""
                if self._is_sso_url(current):
                    break
                if "/web/base/" in current and "logindisp" not in current:
                    break  # already on the EAM shell
                await page.wait_for_timeout(1000)
            if self._is_sso_url(page.url or ""):
                if username and password:
                    await self._handle_sso_login(page, username, password, timeout)
                else:
                    raise RuntimeError(
                        "Navigated to a Microsoft SSO login page but no "
                        "username/password were provided"
                    )
            return {"url": page.url}

        if action == "wait_for_selector":
            await page.wait_for_selector(step["selector"], timeout=timeout)
            return {"selector": step["selector"]}

        if action == "fill":
            await page.fill(step["selector"], step.get("value", ""), timeout=timeout)
            return {"selector": step["selector"]}

        if action == "click":
            selector = step["selector"]
            probe_ms = float(step.get("download_probe_ms", 2000))
            holder: dict = {}
            event = asyncio.Event()

            def _on_download(download) -> None:
                holder["download"] = download
                event.set()

            page.on("download", _on_download)
            try:
                await page.click(selector, timeout=timeout)
                # Give a download triggered by the click a short window to start.
                try:
                    await asyncio.wait_for(event.wait(), timeout=probe_ms / 1000.0)
                except asyncio.TimeoutError:
                    pass
            finally:
                page.remove_listener("download", _on_download)

            download = holder.get("download")
            if download is not None:
                saved = await self._save_download(page, download, download_dir)
                return {"selector": selector, "download": saved}
            return {"selector": selector}

        if action == "wait_for_url_contains":
            await page.wait_for_url(f"**{step['url_contains']}**", timeout=timeout)
            return {"url_contains": step["url_contains"], "url": page.url}

        if action == "wait_for_timeout":
            await page.wait_for_timeout(int(step.get("timeout_ms", timeout)))
            return {"timeout_ms": int(step.get("timeout_ms", timeout))}

        if action == "wait_for_download":
            async with page.expect_download(timeout=timeout) as download_info:
                download = await download_info.value
            saved = await self._save_download(page, download, download_dir)
            return {"download": saved}

        raise ValueError(f"Unknown step action {action!r}")

    # ------------------------------------------------------------------ #
    # Replay
    # ------------------------------------------------------------------ #
    async def run_recording(self, recording_id: str,
                            cdp_endpoint: Optional[str] = None,
                            headless: bool = False,
                            username: Optional[str] = None,
                            password: Optional[str] = None) -> dict:
        """Execute every step of a saved recording against a browser.

        Returns ``{"status": "done"|"failed", "output": ..., "error": ...}``.
        On failure the run stops at the failing step and ``output`` holds the
        per-step results collected up to that point.
        """
        recording = self.get_recording(recording_id)
        if recording is None:
            return {
                "status": "failed",
                "output": None,
                "error": f"Recording {recording_id!r} not found",
            }

        steps = recording.get("steps", []) or []
        endpoint = cdp_endpoint or recording.get("cdp_endpoint")
        results: List[dict] = []
        downloads: List[dict] = []

        playwright = browser = page = None
        owns_browser = False
        try:
            playwright, browser, page, owns_browser = await self._connect_browser(
                endpoint, headless)
            download_dir = self.storage_dir / "downloads"
            download_dir.mkdir(parents=True, exist_ok=True)

            for index, step in enumerate(steps):
                action = step.get("action")
                try:
                    result = await self._run_step(
                        page, step, index, username, password, download_dir)
                    if isinstance(result, dict) and result.get("download"):
                        downloads.append(result["download"])
                    results.append({
                        "step": index,
                        "action": action,
                        "status": "done",
                        "output": result,
                    })
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
                    results.append({
                        "step": index,
                        "action": action,
                        "status": "failed",
                        "error": error,
                    })
                    return {
                        "status": "failed",
                        "output": results,
                        "error": error,
                        "step": index,
                        "downloads": downloads,
                    }

            return {
                "status": "done",
                "output": results,
                "error": None,
                "downloads": downloads,
            }
        except Exception as exc:
            return {
                "status": "failed",
                "output": results,
                "error": f"{type(exc).__name__}: {exc}",
                "downloads": downloads,
            }
        finally:
            if page is not None:
                try:
                    await page.close()
                except Exception:
                    pass
            await self._close_browser(playwright, browser, owns_browser)

    def run_recording_sync(self, recording_id: str,
                           cdp_endpoint: Optional[str] = None,
                           headless: bool = False,
                           username: Optional[str] = None,
                           password: Optional[str] = None) -> dict:
        """Synchronous wrapper around :meth:`run_recording`.

        Only usable when no asyncio event loop is already running; otherwise
        await :meth:`run_recording` directly.
        """
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.run_recording(
                recording_id, cdp_endpoint=cdp_endpoint, headless=headless,
                username=username, password=password))
        raise RuntimeError(
            "run_recording_sync cannot be used while an event loop is running; "
            "await run_recording() instead")


if __name__ == "__main__":
    engine = RecorderEngine()
    for recording in engine.list_recordings():
        print(recording)
