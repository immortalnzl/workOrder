#!/usr/bin/env python3
"""
EAM IPM Changer Module
======================
Handles IPM schedule changes for assets.
"""

from typing import Optional, Dict, Any, List
from playwright.async_api import Frame, BrowserContext, Page
from playwright.async_api import async_playwright
from typing import Optional
import os
from pathlib import Path
from urllib.parse import urlparse

from browser_automation.eam_locators import (
    ASSET_LOCATORS,
    ASSET_RECORD_LOCATORS,
    get_environment_config,
)

from browser_automation.xlsx import read_ipm_input, write_ipm_results, IPM_RESULT_COLUMNS, IPM_CODE_COL
from browser_automation.auth import EAMAuth
from browser_automation.navigator import EAMNavigator


class IPMChangeMode:
    """How to apply the IPM change."""
    EDIT = "edit"          # Try to edit existing row (current behavior)
    DELETE_CREATE = "delete_create"  # Delete old, create new (often required in EAM)


class IPMChanger:
    """Handles IPM schedule changes for assets."""

    def __init__(self, page, auth, navigator):
        self.page = page
        self.auth = auth
        self.navigator = navigator

    async def change_ipm_schedules(self, input_path: str, output_path: str,
                                   username: Optional[str] = None,
                                   password: Optional[str] = None,
                                   mode: str = IPMChangeMode.DELETE_CREATE
                                   ) -> Dict[str, Any]:
        """Process IPM schedule changes from an input spreadsheet.

        For every row of the ``IPM Changes`` sheet: (re)use the signed-in EAM
        session, open the asset record, switch to the IPM Schedules tab
        (tab code ``ppm``), edit the grid row matching ``Current IPM``, set the
        new IPM code and date, and save.  Per-asset OK/FAILED results are
        written to the ``IPM Results`` sheet of ``output_path``.

        When attached to Chromium over CDP the browser is only disconnected on
        exit (never closed), so the signed-in EAM session persists.
        """
        if username:
            self.auth.username = username
        if password:
            self.auth.password = password

        if not await self.auth.ensure_signed_in(username, password):
            raise RuntimeError(
                "No EAM session and no credentials available - "
                "sign in to EAM first (--username/--password or the "
                "EAM_USERNAME/EAM_PASSWORD env vars)."
            )

        rows = read_ipm_input(input_path)
        total = len(rows)
        print(f"IPM change: {total} asset(s) to process "
              f"(environment={self.navigator.environment}, tenant={self.navigator.tenant})")

        results: List[Dict[str, str]] = []
        done = 0
        failed = 0

        edit_sel = ASSET_RECORD_LOCATORS["ipm_edit_button"]
        save_sel = ASSET_RECORD_LOCATORS["ipm_save_button"]
        cancel_sel = ASSET_RECORD_LOCATORS["ipm_cancel_button"]
        code_sel = ASSET_RECORD_LOCATORS["ipm_code_field"]
        date_sel = ASSET_RECORD_LOCATORS["ipm_date_field"]
        row_sel = ASSET_RECORD_LOCATORS["ipm_grid_row"]
        cell_sel = ASSET_RECORD_LOCATORS["ipm_grid_cell"]

        for idx, row in enumerate(rows, 1):
            asset = row.get("asset_number", "")
            current_ipm = row.get("current_ipm", "")
            new_ipm_code = row.get("new_ipm_code", "")
            new_ipm_date = row.get("new_ipm_date", "")
            notes = row.get("notes", "")
            result = {
                "Asset Number": asset,
                "Current IPM": current_ipm,
                "New IPM Code": new_ipm_code,
                "New IPM Date": new_ipm_date,
                "Status": "FAILED",
                "Error Message": "",
                "Notes": notes,
            }

            try:
                print(f"  [{idx}/{total}] {asset}: IPM {current_ipm} -> "
                      f"{new_ipm_code} ({new_ipm_date}) [mode={mode}]")

                # Assets list frame -> open this asset's record view.
                list_frame = await self.navigator.navigate_to_assets()
                record_frame = await self.navigator.open_asset_record(asset, list_frame)

                # IPM Schedules tab (code "ppm").
                await self.navigator.open_asset_record_tab(record_frame, "ppm")
                await self.auth.wait_for_mask_clear()

                # Wait for the IPM grid to render.
                grid = record_frame.locator(ASSET_RECORD_LOCATORS["grid"])
                try:
                    await grid.first.wait_for(state="visible", timeout=15000)
                except Exception:
                    print(f"    WARNING: IPM grid did not become visible for {asset}")

                # Find the row whose IPM column matches Current IPM.
                rows_loc = record_frame.locator(row_sel)
                target_row = None
                n = await rows_loc.count()
                for i in range(n):
                    cells = rows_loc.nth(i).locator(cell_sel)
                    if await cells.count() == 0:
                        continue
                    code_text = (await cells.nth(IPM_CODE_COL).inner_text()).strip()
                    if code_text and code_text == current_ipm:
                        target_row = rows_loc.nth(i)
                        break
                if target_row is None:
                    raise RuntimeError(
                        f"no IPM schedule row matches Current IPM {current_ipm!r}"
                    )

                if mode == IPMChangeMode.EDIT:
                    # --- EDIT MODE (original behavior) ---
                    # Select the row, then click its edit button
                    await target_row.locator(cell_sel).first.click(timeout=20000)
                    await self.auth.wait_for_mask_clear()

                    edit = target_row.locator(edit_sel)
                    if await edit.count() == 0:
                        edit = record_frame.locator(edit_sel)
                    if await edit.count() == 0:
                        raise RuntimeError("no IPM edit button found")
                    await edit.first.click(timeout=20000)
                    await self.auth.wait_for_mask_clear()

                    # Set the new IPM code and date.
                    code_field = record_frame.locator(code_sel)
                    if await code_field.count() == 0:
                        raise RuntimeError("no IPM code field found")
                    await code_field.first.fill(new_ipm_code)

                    date_field = record_frame.locator(date_sel)
                    if await date_field.count() == 0:
                        raise RuntimeError("no IPM date field found")
                    await date_field.first.fill(new_ipm_date)

                    # Save (Submit for IPM grid).
                    save = record_frame.locator(save_sel)
                    if await save.count() == 0:
                        raise RuntimeError("no IPM save button found")
                    await save.first.click(timeout=20000)
                    await self.auth.wait_for_mask_clear()

                else:
                    # --- DELETE + CREATE MODE (often required in EAM) ---
                    # 1. Select the row
                    await target_row.locator(cell_sel).first.click(timeout=20000)
                    await self.auth.wait_for_mask_clear()

                    # 2. Click Delete (uft-id-deleterec)
                    delete_btn = target_row.locator(ASSET_RECORD_LOCATORS["ipm_delete_button"])
                    if await delete_btn.count() == 0:
                        delete_btn = record_frame.locator(ASSET_RECORD_LOCATORS["ipm_delete_button"])
                    if await delete_btn.count() == 0:
                        raise RuntimeError("no IPM delete button found")
                    await delete_btn.first.click(timeout=20000)
                    await self.auth.wait_for_mask_clear()

                    # 3. Confirm deletion if dialog appears (OK button uft-id-ok)
                    ok_btn = record_frame.locator("a.uft-id-ok")
                    if await ok_btn.count() > 0:
                        await ok_btn.first.click(timeout=5000)
                        await self.auth.wait_for_mask_clear()

                    # 4. Click Add PM / New Record (uft-id-newrec)
                    add_btn = record_frame.locator(ASSET_RECORD_LOCATORS["ipm_add_button"])
                    if await add_btn.count() == 0:
                        raise RuntimeError("no IPM add button (uft-id-newrec) found")
                    await add_btn.first.click(timeout=20000)
                    await self.auth.wait_for_mask_clear()

                    # 5. Fill in the new IPM code and date
                    code_field = record_frame.locator(code_sel)
                    if await code_field.count() == 0:
                        raise RuntimeError("no IPM code field found")
                    await code_field.first.fill(new_ipm_code)

                    date_field = record_frame.locator(date_sel)
                    if await date_field.count() == 0:
                        raise RuntimeError("no IPM date field found")
                    await date_field.first.fill(new_ipm_date)

                    # 6. Submit (uft-id-savere)
                    save = record_frame.locator(save_sel)
                    if await save.count() == 0:
                        raise RuntimeError("no IPM submit button (uft-id-savere) found")
                    await save.first.click(timeout=20000)
                    await self.auth.wait_for_mask_clear()

                result["Status"] = "OK"
                done += 1
                print(f"    OK - {asset} updated")

            except Exception as exc:
                failed += 1
                result["Error Message"] = f"{type(exc).__name__}: {exc}"
                print(f"    FAILED - {asset}: {result['Error Message'][:200]}")
                # Try to cancel any open edit so the next asset starts clean.
                try:
                    cancel = record_frame.locator(cancel_sel)
                    if await cancel.count() > 0:
                        await cancel.first.click()
                except Exception:
                    pass

            results.append(result)

        write_ipm_results(results, output_path)

        summary = {
            "total": total,
            "done": done,
            "failed": failed,
            "output": str(output_path),
            "results": results,
        }
        print(f"IPM change complete: {done} OK, {failed} FAILED of {total} "
              f"-> {output_path}")
        return summary


# ============================================================
# Backwards-Compatible Standalone Function
# ============================================================

async def process_ipm_changes(input_path: str, output_path: str,
                              cdp_endpoint: Optional[str] = None,
                              environment: str = "TST",
                              tenant: Optional[str] = None,
                              username: Optional[str] = None,
                              password: Optional[str] = None,
                              mode: str = IPMChangeMode.DELETE_CREATE
                              ) -> Dict[str, Any]:
    """Create service instances and run IPM schedule changes.

    Connects to the shared Chromium over CDP when ``cdp_endpoint`` is given
    (the browser keeps running on exit - only the connection is dropped);
    otherwise a browser is launched for this run and closed when done.
    Credentials fall back to the EAM_USERNAME / EAM_PASSWORD env vars.
    """
    import asyncio
    from playwright.async_api import async_playwright

    username = username or os.environ.get("EAM_USERNAME")
    password = password or os.environ.get("EAM_PASSWORD")

    env_cfg = get_environment_config(environment=environment, tenant=tenant)

    playwright = await async_playwright().start()
    try:
        if cdp_endpoint:
            browser = await playwright.chromium.connect_over_cdp(cdp_endpoint)
            context = browser.contexts[0] if browser.contexts else await browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            )
            # Reuse existing tab
            pages = context.pages
            if pages:
                host = urlparse(env_cfg["base_url"]).netloc
                page = None
                for pg in pages:
                    if host and host in (pg.url or ''):
                        page = pg
                        break
                if page is None:
                    page = pages[0]
            else:
                page = await context.new_page()
        else:
            browser = await playwright.chromium.launch(headless=False)
            context = await browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            )
            page = await context.new_page()

        auth = EAMAuth(page, env_cfg["login_url"], env_cfg["base_url"])
        auth.username = username
        auth.password = password

        navigator = EAMNavigator(page, context, env_cfg["base_url"], auth)
        navigator.environment = env_cfg["environment"]
        navigator.tenant = env_cfg["tenant"]

        ipm_changer = IPMChanger(page, auth, navigator)

        if not await auth.ensure_signed_in(username, password):
            raise RuntimeError(
                "No EAM session and no credentials available - "
                "sign in to EAM first."
            )

        return await ipm_changer.change_ipm_schedules(input_path, output_path, username, password, mode)
    finally:
        if not cdp_endpoint and browser:
            await browser.close()
        await playwright.stop()
