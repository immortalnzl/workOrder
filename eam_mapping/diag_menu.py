#!/usr/bin/env python3
"""Diagnose main menu open behavior."""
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
        btn = page.locator("a.x-btn:has-text('Work')").first
        print("Work btn count:", await btn.count())
        if await btn.count():
            print("btn class:", await btn.get_attribute("class"))
            print("btn inner:", repr(await btn.inner_text()))
            await btn.click(timeout=5000)
            await asyncio.sleep(1.5)
        menus = page.locator("div.x-menu")
        print("div.x-menu count:", await menus.count())
        for i in range(await menus.count()):
            m = menus.nth(i)
            print(f"  menu[{i}] id={await m.get_attribute('id')} class={await m.get_attribute('class')} visible={await m.is_visible()} style={await m.get_attribute('style')}")
            items = m.locator(":scope > div.x-menu-item")
            print(f"    direct items: {await items.count()}")
            for j in range(await items.count()):
                it = items.nth(j)
                txt = await it.inner_text()
                cls = await it.get_attribute("class")
                print(f"      item[{j}] text={txt!r} class={cls[:80]}")
        # also look for any element containing 'Setup' or 'Work Orders' text recently added
        print("--- elements with text Work Orders / Setup ---")
        for loc, name in [(page.get_by_text("Work Orders"), "Work Orders"),
                          (page.get_by_text("Setup"), "Setup")]:
            try:
                print(name, "count:", await loc.count())
            except Exception as e:
                print(name, "err", e)
        try:
            await browser.close()
        except Exception:
            pass

asyncio.run(main())
