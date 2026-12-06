#!/usr/bin/env python3
"""Diagnostic: check page state and content."""
import asyncio
import sys
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        ctx = browser.contexts[0]
        page = ctx.pages[0]

        print(f"URL: {page.url}")
        print(f"Frames: {len(page.frames)}")
        for i, f in enumerate(page.frames):
            print(f"  Frame {i}: url={f.url[:100]} parent={f.parent_frame is not None}")

        # Wait longer for page to settle
        await page.wait_for_timeout(10000)

        content = await page.content()
        print(f"\nContent length: {len(content)}")
        print(f"First 500 chars:\n{content[:500]}")

        # Check for role=tab elements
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

        # Check for iframe elements
        iframes = page.locator("iframe")
        ni = await iframes.count()
        print(f"\nIframe elements: {ni}")

        await browser.close()

asyncio.run(main())
