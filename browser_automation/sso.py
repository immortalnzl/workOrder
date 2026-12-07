#!/usr/bin/env python3
"""
Shared SSO Login Module
=======================
Single implementation of Microsoft Entra ID SSO login flow used by both
EAM export and recorder modules.

Handles:
- Wait for Microsoft login page
- Fill username, click Next
- Fill password, click Sign in
- Handle "Stay signed in?" prompt
- Wait for redirect back to EAM
- PRD/TST environment differences (via base_url/tenant)
"""

from typing import Optional
from playwright.async_api import Page


# Microsoft Entra ID hosts that indicate an SSO login page
MICROSOFT_LOGIN_HOSTS = (
    "login.microsoftonline.com",
    "login.microsoft.com",
    "login.live.com",
    "sts.microsoft.com",
)

# Selectors for the Microsoft SSO login flow (stable across environments)
SSO_USERNAME_SELECTOR = "input[name='loginfmt']"
SSO_PASSWORD_SELECTOR = "input[name='passwd']"
SSO_NEXT_SELECTOR = "input[type='submit'][value='Next']"
SSO_SIGNIN_SELECTOR = "input[type='submit'][value='Sign in']"
SSO_STAY_SIGNED_IN_SELECTOR = "input[id='idSIButton9']"


def is_sso_url(url: Optional[str]) -> bool:
    """Check if a URL is a Microsoft SSO login page."""
    lowered = (url or "").lower()
    return any(host in lowered for host in MICROSOFT_LOGIN_HOSTS)


async def handle_sso_login(
    page: Page,
    username: str,
    password: str,
    base_url: str,
    timeout: int = 30000,
    stay_signed_in_timeout: int = 10000,
) -> None:
    """
    Sign in through Microsoft Entra ID after landing on an SSO page.

    Args:
        page: Playwright page object
        username: SSO username (email)
        password: SSO password
        base_url: EAM base URL (e.g., "https://se2.eam.hxgnsmartcloud.com")
        timeout: Timeout in ms for selector waits and clicks
        stay_signed_in_timeout: Timeout in ms for "Stay signed in?" prompt
    """
    # Wait for and fill username
    await page.wait_for_selector(SSO_USERNAME_SELECTOR, timeout=timeout)
    await page.fill(SSO_USERNAME_SELECTOR, username)
    await page.click(SSO_NEXT_SELECTOR, timeout=timeout)

    # Wait for and fill password
    await page.wait_for_selector(SSO_PASSWORD_SELECTOR, timeout=timeout)
    await page.fill(SSO_PASSWORD_SELECTOR, password)
    await page.click(SSO_SIGNIN_SELECTOR, timeout=timeout)

    # Handle "Stay signed in?" prompt - tolerated when it does not appear
    try:
        await page.wait_for_selector(SSO_STAY_SIGNED_IN_SELECTOR, timeout=stay_signed_in_timeout)
        await page.click(SSO_STAY_SIGNED_IN_SELECTOR, timeout=timeout)
    except Exception:
        pass  # Prompt may not appear

    # Wait for redirect back to EAM (the /web/base/COMMON shell)
    await _wait_for_eam_redirect(page, base_url, timeout)


async def _wait_for_eam_redirect(page: Page, base_url: str, timeout: int) -> None:
    """
    Wait for the SSO redirect chain to complete and land on the EAM shell.

    The base_url is used to construct the expected EAM shell URL pattern.
    """
    from urllib.parse import urlparse
    host = urlparse(base_url).netloc

    deadline = timeout * 3  # Allow up to 3x timeout for redirect chain
    waited = 0
    step = 1000

    while waited < deadline:
        url = page.url or ""
        if host and host in url and "/web/base/" in url and "logindisp" not in url:
            # We're back on the EAM shell
            return
        if "login.microsoftonline.com" in url.lower() or "samlconnect" in url.lower():
            # Still in SSO redirect chain
            await page.wait_for_timeout(step)
            waited += step
            continue
        # Some other page - wait a bit more
        await page.wait_for_timeout(step)
        waited += step

    # Final check
    url = (page.url or "").lower()
    if not (host and host in url and "/web/base/" in url):
        raise RuntimeError(
            f"SSO login did not redirect back to EAM shell within {deadline}ms. "
            f"Current URL: {page.url}"
        )


async def ensure_signed_in(
    page: Page,
    base_url: str,
    login_url: str,
    username: Optional[str] = None,
    password: Optional[str] = None,
    timeout: int = 30000,
) -> bool:
    """
    Ensure the browser holds a valid EAM session.

    Returns True when a session is available. If the current page is already
    inside the EAM shell, the existing session is reused. Only when it is not
    do we perform an SSO login (which needs credentials).

    Args:
        page: Playwright page object
        base_url: EAM base URL
        login_url: EAM login URL (with tenant)
        username: SSO username (optional if session exists)
        password: SSO password (optional if session exists)
        timeout: Timeout in ms

    Returns:
        True if signed in, False if no session and no credentials provided
    """
    current = (page.url or "").lower()

    # Already on EAM shell?
    if "/web/base/" in current and "logindisp" not in current:
        return True

    # Need credentials for SSO login
    if not (username and password):
        return False

    # Navigate to login URL and handle SSO
    await page.goto(login_url, wait_until="domcontentloaded")

    # Wait for SSO page to appear
    try:
        await page.wait_for_selector(SSO_USERNAME_SELECTOR, timeout=timeout)
    except Exception:
        # Check if we're already on EAM shell
        current = (page.url or "").lower()
        if "/web/base/" in current and "logindisp" not in current:
            return True
        raise

    # Perform SSO login
    await handle_sso_login(page, username, password, base_url, timeout)
    return True


async def wait_for_eam_shell(
    page: Page,
    base_url: str,
    login_url: str,
    username: Optional[str] = None,
    password: Optional[str] = None,
    timeout: int = 60000,
) -> None:
    """
    Navigate to the EAM login URL and wait for the shell to settle.

    Handles session expiry by automatically re-authenticating if credentials
    are provided. This is the robust entry point for both fresh and CDP-attached
    browsers.

    Args:
        page: Playwright page object
        base_url: EAM base URL
        login_url: EAM login URL (with tenant)
        username: SSO username (for re-auth on expiry)
        password: SSO password (for re-auth on expiry)
        timeout: Total timeout in ms
    """
    from urllib.parse import urlparse
    host = urlparse(base_url).netloc

    await page.goto(login_url, wait_until="domcontentloaded")

    waited = 0
    step = 1000

    while waited < timeout:
        url = (page.url or "").lower()

        # Still in SSO redirect chain?
        if "login.microsoftonline.com" in url or "samlconnect" in url:
            await page.wait_for_timeout(2000)
            waited += 2000
            continue

        # On EAM shell?
        if host and host in url and "/web/base/common" in url:
            return

        # Some other state
        await page.wait_for_timeout(step)
        waited += step

    # Timeout - check final state
    final_url = (page.url or "").lower()

    if "login.microsoftonline.com" in final_url or "samlconnect" in final_url:
        if username and password:
            # Session expired - re-authenticate
            await page.wait_for_selector(SSO_USERNAME_SELECTOR, timeout=timeout)
            await handle_sso_login(page, username, password, base_url, timeout)

            # Verify we landed on EAM shell
            await page.wait_for_timeout(3000)
            if host and host in (page.url or "").lower() and "/web/base/common" in (page.url or "").lower():
                return

        raise RuntimeError(
            "Not signed in to EAM. Please sign in manually or provide credentials."
        )

    raise RuntimeError(f"EAM shell did not load (current URL: {page.url})")


# Re-export commonly used constants for backwards compatibility
__all__ = [
    "MICROSOFT_LOGIN_HOSTS",
    "SSO_USERNAME_SELECTOR",
    "SSO_PASSWORD_SELECTOR",
    "SSO_NEXT_SELECTOR",
    "SSO_SIGNIN_SELECTOR",
    "SSO_STAY_SIGNED_IN_SELECTOR",
    "is_sso_url",
    "handle_sso_login",
    "ensure_signed_in",
    "wait_for_eam_shell",
]