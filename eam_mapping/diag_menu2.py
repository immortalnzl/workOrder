#!/usr/bin/env python3
"""Dump inner HTML of visible menus after clicking Work."""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/eam_mapping/.venv/lib/python3.12/site-packages")
from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0]
        page = ctx.pages[0]
        await page.wait_for_load_state("domcontentloaded")
        await page.locator("a.x-btn:has-text('Work')").first.click(timeout=5000)
        await asyncio.sleep(1.0)
        menus = page.locator("div.x-menu")
        print("total div.x-menu:", await menus.count())
        for i in range(await menus.count()):
            m = menus.nth(i)
            try:
                vis = await m.is_visible()
            except Exception:
                vis = False
            if not vis:
                continue
            mid = await m.get_attribute("id")
            mcls = await m.get_attribute("class")
            html = await m.inner_html()
            print(f"===== VISIBLE MENU {i} id={mid} class={mcls[:60]} =====")
            print(html[:5000])
            print(".....len", len(html))
        try:
            await browser.close()
        except Exception:
            pass

asyncio.run(main())
