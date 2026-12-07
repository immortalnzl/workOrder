#!/usr/bin/env python3
"""
Browser Service - Browser automation functions for EAM session management.

Extracted from eam_server.py to separate concerns.
"""

import asyncio
import json
import os
import re
import urllib.parse
import urllib.request
import urllib.error
from typing import Optional, Dict, Any
from urllib.parse import urlparse, parse_qs

from browser_automation.pool import get_connection_pool, CDPConnectionTimeout
from browser_automation.eam_locators import (
    EAM_ENVIRONMENTS,
    DEFAULT_ENVIRONMENT,
    get_environment_config,
)

# Lazy import for EAMExporter - only import when playwright is available
try:
    from browser_automation.eam_export import EAMExporter
except (ImportError, SystemExit):
    EAMExporter = None

# Default Chrome DevTools Protocol endpoint. Inside Docker Compose this is
# the `chromium` service; on a workstation it is the locally launched Chrome.
# The browser UI can override it per-request by passing `endpoint`.
DEFAULT_CDP_ENDPOINT = os.environ.get("CDP_ENDPOINT", "http://127.0.0.1:9222")

# The EAM host. Used to decide which browser tabs belong to EAM and which
# cookies have to go when the connection is cancelled.
DEFAULT_EAM_BASE_URL = os.environ.get("EAM_BASE_URL", "https://se2.eam.hxgnsmartcloud.com")

# Microsoft Entra ID hosts. The EAM session itself lives in a cookie on the
# EAM host, but the SSO token that silently re-authenticates it lives on one
# of these - so both have to be cleared for a sign-out to stick.
SSO_DOMAINS = (
    'login.microsoftonline.com',
    'login.microsoft.com',
    'login.live.com',
)

# LocalStorage keys the EAM shell may use to hold the session eamid. The
# exact key varies by EAM version, so several candidates are tried in order.
EAMID_LOCAL_STORAGE_KEYS = ('eamid', 'EAMID', 'eamId', 'EAM_SESSION_ID', 'sessionId')


class CDPNavigationTimeout(Exception):
    """Raised when a page navigation operation times out."""
    def __init__(self, url: str, timeout: float, message: str = None):
        self.url = url
        self.timeout = timeout
        self.message = message or f"Navigation to {url} timed out after {timeout}s"
        super().__init__(self.message)


def _is_sso_url(url: str) -> bool:
    """True when the URL points at one of the Microsoft Entra ID hosts."""
    lowered = (url or '').lower()
    return any(domain in lowered for domain in SSO_DOMAINS)


def _is_eam_url(url: str, base_url: str = DEFAULT_EAM_BASE_URL) -> bool:
    """True when the URL points at the EAM host."""
    host = urlparse(base_url).netloc.lower()
    return bool(host) and host in (url or '').lower()


def _cdp_json(endpoint: str, path: str, timeout: int = 5):
    """Fetch a JSON document from the DevTools HTTP endpoint.

    Returns the parsed document, or None when the endpoint is unreachable.
    """
    url = endpoint.rstrip('/') + path
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except Exception:
        return None


def _extract_eamid_from_url(url: str) -> str | None:
    """Pull the session ``eamid`` UUID out of a loadmain URL, if present."""
    if not url:
        return None
    try:
        qs = parse_qs(urlparse(url).query)
        vals = qs.get('eamid')
        if vals:
            return vals[0]
    except Exception:
        pass
    return None


async def _clear_cookies_impl(endpoint: str, eam_host: str) -> int:
    """Internal async implementation of cookie clearing."""
    import re

    # Match the EAM host and the SSO hosts, with or without a leading dot.
    domains = [d for d in ([eam_host.lower()] if eam_host else []) + list(SSO_DOMAINS)]
    domain_re = re.compile(
        r'^(?:.*\.)?(?:' + '|'.join(re.escape(d) for d in domains) + r')$',
        re.IGNORECASE)

    pool = get_connection_pool(endpoint)
    browser, created_at = await pool.acquire()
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
    except CDPConnectionTimeout:
        # Re-raise so caller knows about the timeout
        raise
    finally:
        # Return connection to pool (not closing browser)
        try:
            await pool.release(browser, created_at)
        except Exception:
            pass


def _clear_cookies(endpoint: str, eam_host: str) -> int:
    """Delete the EAM and SSO cookies from the browser.

    Returns the number of cookies that were removed.
    """
    return asyncio.run(_clear_cookies_impl(endpoint, eam_host))


def check_cdp(endpoint: str):
    """Check whether a Chrome DevTools Protocol endpoint is reachable.

    Returns (reachable, detail). Uses the HTTP /json/version endpoint that
    Chrome exposes on its remote-debugging port.
    """
    import json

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


def check_eam_session(endpoint: str, base_url: str = DEFAULT_EAM_BASE_URL):
    """Check whether the browser holds a signed-in EAM session.

    A signed-in session means the browser has a tab open on the EAM host that
    is *not* the login page. The DevTools /json/list endpoint exposes every
    open tab, so no Playwright connection is needed - which keeps this check
    cheap enough to poll every few seconds.

    Returns (signed_in, detail, has_session_tabs). The third value says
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


def connect_eam_session(endpoint: str, login_url: str) -> Dict[str, Any]:
    """Point the browser at the EAM login page.

    After a disconnect the browser is left on a blank tab, so the noVNC
    console would show nothing useful. This navigates the browser to the EAM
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


def _open_blank_tab(endpoint: str) -> bool:
    """Open a blank tab in the browser.

    Chrome shuts down when its last tab is closed, so a spare tab keeps it
    alive while the EAM tabs are being closed. Returns True on success.
    """
    return _open_tab(endpoint, 'about:blank')


def _ensure_blank_tab(endpoint: str) -> bool:
    """Make sure the browser has at least one blank tab.

    An existing blank tab is reused, so repeated disconnects do not leave a
    trail of empty tabs behind. Returns True when a blank tab is available.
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


def _navigate_existing_tab(endpoint: str, url: str, navigation_timeout: float = 30.0) -> bool:
    """Navigate an existing tab to the given URL.

    An EAM/SSO tab is preferred, but a blank tab is reused too - that is the
    safety tab a disconnect leaves behind, and reusing it stops tabs from
    piling up.

    Returns True when a tab was found and navigated.
    """
    async def run():
        pool = get_connection_pool(endpoint)
        browser, created_at = await pool.acquire()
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
                    await asyncio.wait_for(
                        page.goto(url, wait_until='domcontentloaded'),
                        timeout=navigation_timeout
                    )
                    return True
                except asyncio.TimeoutError:
                    # Try next candidate
                    continue
                except Exception:
                    # Try next candidate
                    continue
            return False
        except CDPConnectionTimeout:
            return False
        finally:
            # Return connection to pool (not closing browser)
            try:
                await pool.release(browser, created_at)
            except Exception:
                pass

    return asyncio.run(run())


def disconnect_eam_session(endpoint: str, base_url: str = DEFAULT_EAM_BASE_URL) -> Dict[str, Any]:
    """End the EAM session in the browser.

    Three things happen, in this order:

    1. A blank safety tab is opened. Chrome exits when its last tab is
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

    # 1. Safety tab. Without it, closing the last EAM tab would take the
    #    whole browser (and the signed-in profile) down with it. Reuse an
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

    # 3. Close the EAM tabs. /json/close/<target-id> is the DevTools HTTP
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


def read_eam_session_id(endpoint: str, base_url: str = DEFAULT_EAM_BASE_URL) -> Dict[str, Any]:
    """Read the EAM session id (eamid) from a signed-in Chrome session.

    Sources, in order:

      1. localStorage of every signed-in EAM page tab - the keys listed in
         EAMID_LOCAL_STORAGE_KEYS, then any key whose name is 'eamid'
         regardless of case. This is how the session persists the eamid after
         the user signs in through the noVNC console.
      2. the ``eamid`` query parameter of any EAM tab's loadmain URL.

    Returns a dict with ``eamid`` (str or None), ``source`` ('localStorage'|
    'url'|None), ``detail`` and ``errors``. When no eamid is found,
    ``storageKeys`` lists the localStorage key names held by the EAM tabs so
    the correct key name can be identified.
    """
    import json

    result = {'eamid': None, 'source': None, 'detail': '', 'errors': [],
              'storageKeys': []}

    async def run():
        pool = get_connection_pool(endpoint)
        browser, created_at = await pool.acquire()
        try:
            host = urlparse(base_url).netloc.lower()
            target_pages = []
            for context in browser.contexts:
                for page in context.pages:
                    url = (page.url or '').lower()
                    if not host or host not in url:
                        continue
                    if 'logindisp' in url:
                        continue
                    target_pages.append(page)

            if not target_pages:
                result['detail'] = 'No signed-in EAM page tab is open in the browser'
                return

            # 1. Read the eamid from the session's localStorage on every
            #    signed-in EAM tab - the exact key name varies by EAM
            #    version, so the candidate keys are tried first, then any
            #    key whose name is 'eamid' regardless of case.
            for page in target_pages:
                try:
                    storage = await page.evaluate(
                        "(keys) => {"
                        "  const out = {found: {}, all: []};"
                        "  try {"
                        "    for (let i = 0; i < localStorage.length; i++) {"
                        "      const k = localStorage.key(i);"
                        "      if (k) out.all.push(k);"
                        "    }"
                        "  } catch(e) {}"
                        "  for (const k of keys) {"
                        "    try { const v = localStorage.getItem(k); if (v) out.found[k] = v; } catch(e) {}"
                        "  }"
                        "  return out;"
                        "}",
                        list(EAMID_LOCAL_STORAGE_KEYS),
                    )
                    if not result['storageKeys']:
                        result['storageKeys'] = (storage or {}).get('all', [])
                    found = (storage or {}).get('found', {})
                    for key in EAMID_LOCAL_STORAGE_KEYS:
                        value = found.get(key)
                        if value:
                            result['eamid'] = value
                            result['source'] = 'localStorage'
                            result['detail'] = (
                                f"eamid read from localStorage key '{key}' "
                                'on a signed-in EAM tab'
                            )
                            return
                    # Any key named eamid, regardless of case.
                    for key, value in found.items():
                        if key.lower() == 'eamid':
                            result['eamid'] = value
                            result['source'] = 'localStorage'
                            result['detail'] = (
                                f"eamid read from localStorage key '{key}' "
                                'on a signed-in EAM tab'
                            )
                            return
                except Exception as exc:
                    result['errors'].append(f'localStorage: {exc}')

            # 2. Fall back to the eamid query parameter of any EAM tab URL.
            for page in target_pages:
                url_eamid = _extract_eamid_from_url(page.url or '')
                if url_eamid:
                    result['eamid'] = url_eamid
                    result['source'] = 'url'
                    result['detail'] = 'eamid read from an EAM tab URL'
                    return

            result['detail'] = (
                'No eamid found in localStorage or any EAM tab URL'
            )
        except CDPConnectionTimeout as exc:
            result['errors'].append(f'Connection timeout: {exc}')
        finally:
            # Return connection to pool (not closing browser)
            try:
                await pool.release(browser, created_at)
            except Exception:
                pass

    asyncio.run(run())
    return result


def navigate_to_screen(
    endpoint: str,
    code: str,
    eamid: str | None = None,
    environment: str = 'TST',
    base_url: str = DEFAULT_EAM_BASE_URL,
    navigation_timeout: float = 30.0,
) -> Dict[str, Any]:
    """Navigate the container's signed-in Chrome to an EAM screen by code.

    Builds the direct ``loadmain`` URL for the given
    ``SYSTEM_FUNCTION_NAME`` / ``USER_FUNCTION_NAME`` code and navigates an
    existing EAM page tab to it, so the screen opens inside the browser that
    already holds the signed-in EAM session.

    ``eamid`` is the session UUID that appears in loadmain URLs. When not supplied,
    it is auto-extracted by clicking the appropriate top-level tab (Assets, Work
    Orders, etc.) if currently on the COMMON page, then reading it from the
    loaded iframe's URL.

    Returns a dict with ``ok``, ``code``, ``url``, and optional ``error``.
    """
    result = {'ok': False, 'code': code, 'url': '', 'errors': []}

    # Resolve the tenant for the URL.
    env_cfg = get_environment_config(environment=environment)
    tenant = env_cfg['tenant'] if env_cfg else None
    if not tenant:
        tenant = 'QVMKX1703101517_TST' if str(environment).upper() == 'TST' else 'QVMKX1703101517_PRD'

    # Map SFN codes to top-level tab names
    SFN_TO_TAB = {
        'OSOBJA': 'Assets',
        'WSJOBS': 'Work Orders',
        'PSPORD': 'Purchase Orders',
        'PSPORH': 'Purchase Orders',
        'SSRECV': 'PO Receipts',
        'SSPART': 'Parts',
        'WSJOBA': 'Work Orders',  # PRD only, under Work > Setup
        'WSVITE': 'Purchase Orders',  # Vendor Items - under Purchasing menu
    }

    async def run():
        pool = get_connection_pool(endpoint)
        browser, created_at = await pool.acquire()
        try:
            # Find an existing EAM page tab (not the login page)
            target_page = None
            host = urlparse(base_url).netloc.lower()
            for context in browser.contexts:
                for page in context.pages:
                    url = (page.url or '').lower()
                    if not host or host not in url:
                        continue
                    if 'logindisp' in url:
                        continue
                    target_page = page
                    break
                if target_page:
                    break

            if not target_page:
                result['errors'].append('No EAM page tab found to navigate.')
                return

            # Try to get eamid from current page URL
            current_eamid = _extract_eamid_from_url(target_page.url or '')

            # Also check iframe URLs for eamid (COMMON page has no eamid but iframes do)
            if not current_eamid:
                for frame in target_page.frames:
                    frame_eamid = _extract_eamid_from_url(frame.url or '')
                    if frame_eamid:
                        current_eamid = frame_eamid
                        break

            # If no eamid (e.g., on COMMON page with no loaded iframes), click the appropriate top-level tab
            # to load the screen iframe which will have the eamid in its URL
            if not current_eamid and not eamid:
                tab_name = SFN_TO_TAB.get(code.upper())
                if tab_name:
                    try:
                        # Click the top-level tab
                        tab = target_page.get_by_role('tab', name=tab_name)
                        await tab.click(timeout=15000, force=True)
                        await target_page.wait_for_timeout(8000)

                        # Wait for loading mask to clear
                        for _ in range(60):
                            try:
                                masks = target_page.locator('div.x-mask:visible')
                                if await masks.count() == 0:
                                    break
                            except Exception:
                                break
                            await target_page.wait_for_timeout(1000)

                        # Find the iframe with the target SFN and extract eamid
                        for frame in target_page.frames:
                            if f'SYSTEM_FUNCTION_NAME={code.upper()}' in (frame.url or ''):
                                current_eamid = _extract_eamid_from_url(frame.url or '')
                                if current_eamid:
                                    break
                    except Exception as exc:
                        result['errors'].append(f'Failed to click tab {tab_name}: {exc}')
                        return

            # Resolve the eamid: parameter > auto-extracted > fail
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

            # Navigate the existing EAM page with timeout.
            try:
                await asyncio.wait_for(
                    target_page.goto(url, wait_until='domcontentloaded'),
                    timeout=navigation_timeout
                )
                result['ok'] = True
            except asyncio.TimeoutError:
                raise CDPNavigationTimeout(url, navigation_timeout)
            except Exception as exc:
                result['errors'].append(f'navigate: {exc}')
        except CDPConnectionTimeout as exc:
            result['errors'].append(f'Connection timeout: {exc}')
        except CDPNavigationTimeout as exc:
            result['errors'].append(f'Navigation timeout: {exc}')
        finally:
            # Return connection to pool (not closing browser)
            try:
                await pool.release(browser, created_at)
            except Exception:
                pass

    asyncio.run(run())
    return result