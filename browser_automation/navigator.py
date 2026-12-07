#!/usr/bin/env python3
"""
EAM Navigation Module
=====================
Handles navigation within the EAM application: tabs, iframes, grids, and record views.
"""

from typing import Optional
from urllib.parse import urlparse
from playwright.async_api import Page, Frame, BrowserContext

from browser_automation.eam_locators import (
    WO_LOCATORS,
    ASSET_LOCATORS,
    ASSET_RECORD_LOCATORS,
    COMMON_LOCATORS,
)


class EAMNavigator:
    """Handles navigation within EAM application."""

    def __init__(self, page: Page, context: BrowserContext, base_url: str, auth):
        self.page = page
        self.context = context
        self.base_url = base_url
        self.auth = auth  # Reference to EAMAuth for wait_for_mask_clear, wait_for_network_idle

    def _pick_existing_page(self) -> Page:
        """Return an existing tab to drive, preferring one already on EAM.

        Opening a fresh tab would lose the signed-in EAM session and clutter
        the user's browser, so always reuse what is already open.
        """
        pages = self.context.pages
        if not pages:
            return self.context.new_page()
        host = urlparse(self.base_url).netloc
        for pg in pages:
            if host and host in (pg.url or ''):
                return pg
        return pages[0]

    async def wait_for_tab(self, tab_name: str, timeout_ms: int = 60000):
        """Wait until a top-level EAM tab is present and visible.

        The EAM shell renders its tab strip asynchronously, so 'networkidle'
        can fire before the tabs exist.  Poll explicitly instead.
        """
        locator = self.page.get_by_role("tab", name=tab_name)
        deadline = timeout_ms
        waited = 0
        while waited < deadline:
            try:
                if await locator.count() > 0 and await locator.first.is_visible():
                    return locator.first
            except Exception:
                pass
            await self.page.wait_for_timeout(1000)
            waited += 1000
        raise RuntimeError(
            f"Could not find the '{tab_name}' tab (current URL: {self.page.url}). "
            "The EAM session may have expired - please sign in again."
        )

    async def click_tab(self, tab_name: str, timeout_ms: int = 60000):
        """Click a top-level EAM tab, tolerating the ExtJS loading mask.

        The shell renders a full-page ``div.x-mask`` while it loads, and that
        mask intercepts pointer events, so a plain ``click()`` times out with
        "intercepts pointer events".  Wait for the mask to clear first, then
        fall back to a forced click if it reappears mid-click.
        """
        tab = await self.wait_for_tab(tab_name, timeout_ms=timeout_ms)
        await self.auth.wait_for_mask_clear(timeout_ms=30000)
        try:
            await tab.click(timeout=30000)
        except Exception as exc:
            if "intercepts pointer events" not in str(exc):
                raise
            print(f"  (loading mask intercepted the '{tab_name}' click - forcing)")
            await self.auth.wait_for_mask_clear(timeout_ms=60000)
            await tab.click(timeout=30000, force=True)
        return tab

    async def get_frame_by_sfn(self, sfn: str, timeout_ms: int = 30000) -> Frame:
        """Return the iframe whose URL carries SYSTEM_FUNCTION_NAME=<sfn>.

        The EAM shell keeps several tab iframes alive at once (START CENTRE,
        Assets, Parts, ...), so a generic ``iframe[name^='uxtabiframe-']``
        selector resolves to the wrong one.  The function code in the iframe
        URL is the only stable discriminator.
        """
        deadline = timeout_ms
        waited = 0
        while waited < deadline:
            for frame in self.page.frames:
                if f'SYSTEM_FUNCTION_NAME={sfn}' in frame.url:
                    return frame
            await self.page.wait_for_timeout(1000)
            waited += 1000
        raise RuntimeError(
            f"Could not find the '{sfn}' iframe (current URL: {self.page.url})."
        )

    async def get_work_order_frame(self) -> Frame:
        """Get the work order list iframe (WSJOBS)."""
        return await self.get_frame_by_sfn(WO_LOCATORS["sfn"])

    async def reveal_grid_toolbar(self, frame) -> None:
        """Click 'Expand Right' so the grid toolbar (and export button) is rendered.

        The 'Save Grid To Excel' button only exists in the DOM after the grid
        toolbar is expanded.  ExtJS ids are dynamic, so we locate the control by
        its stable tooltip text.
        """
        expand = frame.locator(WO_LOCATORS["expand_right_button"])
        if await expand.count() == 0:
            raise RuntimeError(
                "Could not find the 'Expand Right' button in the Work Orders frame."
            )
        print("Clicking 'Expand Right' to reveal the grid toolbar...")
        await expand.first.click()
        # Give the grid toolbar time to render
        await self.page.wait_for_timeout(5000)

    async def navigate_to_work_orders(self) -> Frame:
        """Navigate to Work Orders using the recorded workflow."""
        # Check if we're already on the EAM shell (not on login page)
        current_url = (self.page.url or '').lower()
        if 'logindisp' in current_url or 'login.microsoftonline.com' in current_url:
            # Need to establish session first
            await self.auth.goto_eam_shell(self.auth.username, self.auth.password)
        else:
            # Already on EAM shell, just ensure we're on COMMON page
            if '/web/base/common' not in current_url:
                await self.page.goto(f"{self.base_url}/web/base/COMMON", wait_until='domcontentloaded')
                await self.page.wait_for_timeout(3000)

        print("Clicking Work Orders tab...")
        await self.click_tab("Work Orders")

        # Wait for the iframe to load
        await self.page.wait_for_timeout(8000)
        await self.auth.wait_for_mask_clear()

        frame = await self.get_work_order_frame()

        # 'My Work Monitor' is the default dataspy view - no dropdown needed.
        # Expand Right reveals the grid toolbar containing the export button.
        await self.reveal_grid_toolbar(frame)

        # Wait for data to load
        await self.auth.wait_for_network_idle()
        await self.page.wait_for_timeout(2000)

        return frame

    async def navigate_to_assets(self) -> Frame:
        """Navigate to the Assets tab and reveal the grid toolbar."""
        # Check if we're already on the EAM shell (not on login page)
        current_url = (self.page.url or '').lower()
        if 'logindisp' in current_url or 'login.microsoftonline.com' in current_url:
            # Need to establish session first
            await self.auth.goto_eam_shell(self.auth.username, self.auth.password)
        else:
            # Already on EAM shell, just ensure we're on COMMON page
            if '/web/base/common' not in current_url:
                await self.page.goto(f"{self.base_url}/web/base/COMMON", wait_until='domcontentloaded')
                await self.page.wait_for_timeout(3000)

        print("Clicking Assets tab...")
        await self.click_tab("Assets")

        await self.page.wait_for_timeout(10000)
        await self.auth.wait_for_mask_clear()
        frame = await self.get_frame_by_sfn(ASSET_LOCATORS["sfn"])

        # Expand Right reveals the grid toolbar containing the export button
        expand = frame.locator(ASSET_LOCATORS["expand_right_button"])
        if await expand.count() == 0:
            raise RuntimeError(
                "Could not find the 'Expand Right' button in the Assets frame."
            )
        print("Clicking 'Expand Right' to reveal the grid toolbar...")
        await expand.first.click()
        await self.page.wait_for_timeout(5000)
        await self.auth.wait_for_mask_clear()

        await self.auth.wait_for_network_idle()
        await self.page.wait_for_timeout(2000)
        return frame

    async def navigate_to_work_order_details(self, work_order: str) -> Frame:
        """Navigate to a specific work order record view."""
        frame = await self.get_work_order_frame()
        # Find and click the work order row
        rows = frame.locator(WO_LOCATORS["grid_rows"])
        nrows = await rows.count()
        for i in range(nrows):
            code = (await rows.nth(i).locator(WO_LOCATORS["grid_row_code"]).first.inner_text()).strip()
            if code == work_order:
                await rows.nth(i).click(timeout=20000)
                await self.page.wait_for_timeout(5000)
                await self.auth.wait_for_mask_clear()
                return frame
        raise RuntimeError(f"Could not find work order {work_order!r}")

    async def open_asset_record(self, asset_code: Optional[str] = None,
                                frame: Optional[Frame] = None) -> Frame:
        """Open a single asset record and return the OSOBJA frame.

        The asset list grid's first two rows are placeholders
        (``-NOT APPLICABLE`` / ``-UNKNOWN``), so the default is the first
        genuine asset row.  Pass ``asset_code`` to target a specific asset.

        Opening the record requires clicking the row and then pressing
        "Expand Left" (``a.uft-id-collapseleft``) - "Expand Right" is the
        inverse and collapses the record panel back to the list.
        """
        if frame is None:
            frame = await self.navigate_to_assets()

        grid = frame.locator(ASSET_RECORD_LOCATORS["list_grid"]).filter(
            has=frame.locator(ASSET_RECORD_LOCATORS["list_grid_header_text"])
        ).first
        if await grid.count() == 0:
            raise RuntimeError("Could not find the asset list grid.")

        # If asset_code provided, use the grid search field to filter first
        if asset_code:
            search_field = frame.locator(ASSET_RECORD_LOCATORS["list_grid_search_field"]).first
            if await search_field.count() > 0:
                try:
                    await search_field.fill(asset_code)
                    await self.page.wait_for_timeout(2000)
                    await self.auth.wait_for_mask_clear()
                    print(f"Filtered asset grid by search: {asset_code}")
                except Exception as exc:
                    print(f"Search field fill failed, falling back to row scan: {exc}")

        rows = grid.locator(ASSET_RECORD_LOCATORS["list_grid_row"])
        nrows = await rows.count()
        placeholders = set(ASSET_RECORD_LOCATORS["list_grid_placeholders"])

        target = None
        for i in range(nrows):
            cells = rows.nth(i).locator(ASSET_RECORD_LOCATORS["list_grid_cell"])
            if await cells.count() == 0:
                continue
            code = (await cells.first.inner_text()).strip()
            if not code or code in placeholders:
                continue
            if asset_code and code != str(asset_code).strip():
                continue
            target = (i, code)
            break

        if target is None:
            raise RuntimeError(
                f"Could not find asset {asset_code!r} in the asset list grid."
            )

        row_index, code = target
        print(f"Opening asset record {code!r}...")
        cell = rows.nth(row_index).locator(
            ASSET_RECORD_LOCATORS["list_grid_cell"]).first
        await cell.click(timeout=20000)
        await self.page.wait_for_timeout(7000)
        await self.auth.wait_for_mask_clear()

        # "Expand Left" slides the record panel in.
        expand_left = frame.locator(ASSET_RECORD_LOCATORS["expand_left_button"])
        if await expand_left.count() == 0:
            raise RuntimeError(
                "Could not find the 'Expand Left' button - cannot open the "
                "asset record view."
            )
        await expand_left.first.click(timeout=15000)
        await self.page.wait_for_timeout(8000)
        await self.auth.wait_for_mask_clear()

        header = await frame.evaluate(
            """() => {
                const o = {};
                ['pagetitle','recordcode','recorddesc'].forEach(k => {
                    const e = document.querySelector('.' + k);
                    o[k] = e ? (e.innerText || '').trim() : null;
                });
                return o;
            }"""
        )
        if header.get("recordcode") != code:
            raise RuntimeError(
                f"Record view shows {header.get('recordcode')!r} but "
                f"{code!r} was selected."
            )
        print(f"Asset record open: {code} - {header.get('recorddesc')}")
        return frame

    async def open_asset_record_tab(self, frame, tab_code: str,
                                    timeout_ms: int = 30000) -> None:
        """Activate one of the asset record's sub-tabs (e.g. 'evt')."""
        tab = frame.locator(
            f"[role=tab][class*='uft-id-tab-{tab_code}']"
        ).first
        if await tab.count() == 0:
            raise RuntimeError(f"Could not find the '{tab_code}' asset tab.")
        await tab.click(timeout=15000)
        await self.page.wait_for_timeout(4000)
        await self.auth.wait_for_mask_clear()

    async def navigate_to_asset_record(self, asset_code: str) -> Frame:
        """Navigate to a specific asset record by code."""
        frame = await self.navigate_to_assets()
        return await self.open_asset_record(asset_code, frame)

    async def open_work_order_record_tab(self, frame: Frame, tab_code: str,
                                         timeout_ms: int = 30000) -> None:
        """Activate one of the work order record's sub-tabs (e.g. 'cmt', 'tou', 'aco').

        Uses the stable uft-id-tab-<code> class pattern that matches the
        WORK_ORDER_LOCATORS.record_tabs mapping.
        """
        # Map tab_code to the display label used in the uft-id-tab-<label> class
        tab_label_map = {
            "hdr": "Record View",
            "cmt": "Comments",
            "act": "Activities",
            "boo": "Book Labour",
            "vbh": "Book Vendor Hours",
            "par": "Parts",
            "ack": "Checklist",
            "tou": "Tools Usage",
            "aco": "Additional Costs",
            "clo": "Closing",
            "doc": "Documents",
            "cst": "Cost Summary",
            "xer": "Elec.Safe.Results",
        }
        label = tab_label_map.get(tab_code)
        if not label:
            raise ValueError(f"Unknown WSJOBS tab code: {tab_code!r}")

        tab = frame.locator(f"[role=tab][class*='uft-id-tab-{label}']").first
        if await tab.count() == 0:
            raise RuntimeError(f"Could not find the '{label}' (code={tab_code}) work order tab.")
        await tab.click(timeout=15000)
        await self.page.wait_for_timeout(4000)
        await self.auth.wait_for_mask_clear(timeout_ms=timeout_ms)
