#!/usr/bin/env python3
"""Check if we can execute JS and access EAM context on the current page."""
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
        content = await page.content()
        print(f"Content type: {'JSON' if content.strip().startswith('{') else 'HTML'} ({len(content)} chars)")

        # Try to execute JS
        try:
            result = await page.evaluate("() => { return { url: window.location.href, title: document.title, readyState: document.readyState, hasExt: !!window.Ext, hasEAM: !!window.EAM }; }")
            print(f"JS evaluation result: {result}")
        except Exception as e:
            print(f"JS evaluation failed: {e}")

        # Check all frames
        print(f"\nFrames: {len(page.frames)}")
        for i, f in enumerate(page.frames):
            try:
                fc = await f.content()
                print(f"  Frame {i}: url={f.url[:80]} content_len={len(fc)} starts_with={'{' if fc.strip().startswith('{') else '<'}")
            except Exception as e:
                print(f"  Frame {i}: error {e}")

        await browser.close()

asyncio.run(main())
