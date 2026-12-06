#!/usr/bin/env python3
"""Diagnostic: refresh page and wait for ExtJS shell."""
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

        # Reload the page
        print("Reloading page...")
        await page.reload(wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(10000)

        content = await page.content()
        print(f"Content length after reload: {len(content)}")
        print(f"First 300 chars:\n{content[:300]}")

        # Check if HTML or JSON
        if content.strip().startswith("{"):
            print("\n*** Still JSON - waiting for shell... ***")
            # Wait up to 60 seconds for HTML
            waited = 0
            while waited < 60000:
                await asyncio.sleep(5)
                content = await page.content()
                if not content.strip().startswith("{"):
                    print(f"\n*** HTML loaded after {waited+5}s! Length: {len(content)} ***")
                    break
                waited += 5
                print(f"  ...{waited}s still JSON")

        # Check tabs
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

        # Check frames
        print(f"\nFrames: {len(page.frames)}")
        for i, f in enumerate(page.frames):
            print(f"  Frame {i}: url={f.url[:100]} parent={f.parent_frame is not None}")

        await browser.close()

asyncio.run(main())
