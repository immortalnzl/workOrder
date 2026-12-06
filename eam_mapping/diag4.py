#!/usr/bin/env python3
"""Diagnostic: navigate to EAM shell and wait."""
import asyncio
import sys
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        ctx = browser.contexts[0]
        page = ctx.pages[0]

        print(f"Current URL: {page.url}")
        content = await page.content()
        print(f"Content starts with: {content[:80]}")

        # Navigate directly to the EAM shell
        print("\nNavigating to EAM COMMON shell...")
        await page.goto("https://se2.eam.hxgnsmartcloud.com/web/base/COMMON", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(8000)

        content = await page.content()
        print(f"Content length: {len(content)}")
        print(f"First 200 chars:\n{content[:200]}")

        if content.strip().startswith("{"):
            print("*** JSON returned - waiting for shell to load ***")
            waited = 0
            while waited < 90000:
                await asyncio.sleep(5)
                content = await page.content()
                if not content.strip().startswith("{"):
                    print(f"\n*** HTML loaded after {waited+5}s! Length: {len(content)} ***")
                    break
                waited += 5
                if waited % 15000 == 0:
                    print(f"  ...{waited/1000}s still JSON")

        if not content.strip().startswith("{"):
            # Check tabs and frames
            tabs = page.locator("[role=tab]")
            n = await tabs.count()
            print(f"\nTabs found: {n}")
            for i in range(min(n, 10)):
                t = tabs.nth(i)
                try:
                    label = await t.inner_text()
                    print(f"  Tab {i}: {label[:50]}")
                except:
                    pass

            print(f"\nFrames: {len(page.frames)}")
            for i, f in enumerate(page.frames):
                print(f"  Frame {i}: url={f.url[:100]} parent={f.parent_frame is not None}")

        await browser.close()

asyncio.run(main())
