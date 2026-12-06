#!/usr/bin/env python3
"""Try navigating to EAM screens directly to find a working page."""
import asyncio
import sys
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        ctx = browser.contexts[0]
        page = ctx.pages[0]

        # Try navigating to Work Orders screen
        urls_to_try = [
            "https://se2.eam.hxgnsmartcloud.com/web/base/loadmain?SYSTEM_FUNCTION_NAME=WSJOBS",
            "https://se2.eam.hxgnsmartcloud.com/web/base/loadmain?SYSTEM_FUNCTION_NAME=OSOBJA",
        ]

        for url in urls_to_try:
            print(f"\n=== Navigating to {url} ===")
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(8000)
                content = await page.content()
                print(f"  Content length: {len(content)}")
                print(f"  Starts with: {content[:100]}")

                # Check for ExtJS
                try:
                    result = await page.evaluate("() => !!window.Ext")
                    print(f"  Has ExtJS: {result}")
                except Exception as e:
                    print(f"  JS eval error: {e}")

                # Check tabs
                tabs = page.locator("[role=tab]")
                n = await tabs.count()
                print(f"  Tabs found: {n}")

                # Check frames
                print(f"  Frames: {len(page.frames)}")
                for i, f in enumerate(page.frames):
                    fc = await f.content()
                    print(f"    Frame {i}: {len(fc)} chars, url={f.url[:60]}")

            except Exception as e:
                print(f"  Error: {e}")

        await browser.close()

asyncio.run(main())
