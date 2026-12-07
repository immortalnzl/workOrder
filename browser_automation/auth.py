#!/usr/bin/env python3
"""
EAM Authentication Module
=========================
Handles Microsoft Entra ID SSO login and session management.
"""

from typing import Optional
from playwright.async_api import Page

from browser_automation.sso import (
    handle_sso_login,
    ensure_signed_in as sso_ensure_signed_in,
    wait_for_eam_shell,
)


class EAMAuth:
    """Handles authentication for EAM via Microsoft Entra ID SSO."""

    def __init__(self, page: Page, login_url: str, base_url: str):
        self.page = page
        self.login_url = login_url
        self.base_url = base_url
        self.username: Optional[str] = None
        self.password: Optional[str] = None

    async def login_sso(self, username: str, password: str) -> None:
        """Handle Microsoft Entra ID SSO login.

        Works both for a browser we launched ourselves and for one we
        attached to over CDP (the Docker deployment signs in through the
        shared Chrome container).
        """
        print(f"Navigating to EAM login page...")
        # 'networkidle' is unreliable on the EAM shell (it holds long-lived
        # connections), so wait for 'domcontentloaded' instead.
        await self.page.goto(self.login_url, wait_until='domcontentloaded')

        # Wait for Microsoft login page
        await self.page.wait_for_selector("input[name='loginfmt']", timeout=30000)

        print("Entering credentials...")
        await handle_sso_login(self.page, username, password, self.base_url)

        # Wait for redirect to EAM main page
        await self.wait_for_network_idle()
        print("Login complete!")

    async def ensure_signed_in(self, username: Optional[str] = None,
                               password: Optional[str] = None) -> bool:
        """Make sure the browser holds a valid EAM session.

        Returns True when a session is available.  If the current page is
        already inside the EAM shell the existing session is reused; only
        when it is not do we perform an SSO login (which needs credentials).
        """
        self.username = username
        self.password = password

        return await sso_ensure_signed_in(
            self.page, self.base_url, self.login_url, username, password
        )

    async def wait_for_network_idle(self, timeout_ms: int = 15000) -> None:
        """Wait for network idle, but never fail because of it.

        The EAM shell keeps long-lived connections open, so 'networkidle' can
        time out even though the page is fully usable.  Treat a timeout as
        "good enough" instead of aborting the export.
        """
        try:
            await self.page.wait_for_load_state('networkidle', timeout=timeout_ms)
        except Exception:
            pass

    async def wait_for_mask_clear(self, timeout_ms: int = 60000) -> None:
        """Wait until the ExtJS loading mask is gone.

        ExtJS renders a full-screen ``div.x-mask`` while a grid loads.  It
        intercepts pointer events, so any click attempted while it is up
        fails with "intercepts pointer events".
        """
        deadline = timeout_ms
        waited = 0
        while waited < deadline:
            masks = self.page.locator('div.x-mask:visible')
            try:
                if await masks.count() == 0:
                    return
            except Exception:
                return
            await self.page.wait_for_timeout(500)
            waited += 500
        print("Warning: ExtJS loading mask still present after timeout")

    async def goto_eam_shell(self, username: Optional[str] = None,
                             password: Optional[str] = None) -> None:
        """Navigate to the EAM login URL and wait for the shell to settle.

        The login URL bounces through the Microsoft Entra SSO redirect chain
        before landing on /web/base/COMMON.  Waiting for 'domcontentloaded'
        catches the intermediate SSO page, so poll until the URL settles.

        If the session has expired and credentials are available, sign in
        automatically instead of failing.  This is what lets the Docker
        deployment recover on its own after the SSO session times out.
        """
        print(f"Navigating to login URL to establish session...")
        await wait_for_eam_shell(
            self.page, self.base_url, self.login_url, username, password
        )
