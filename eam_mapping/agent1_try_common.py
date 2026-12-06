#!/usr/bin/env python3
"""
Try to navigate to COMMON and see if we get a valid page (not an error).
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Current URL: {page.url}")

        # Try navigating to COMMON
        try:
            await page.goto("https://se2.eam.hxgnsmartcloud.com/web/base/COMMON",
                           wait_until='domcontentloaded', timeout=30000)
            await page.wait_for_timeout(5000)
            print(f"After goto COMMON: {page.url}")
            content = await page.content()
            print(f"Page length: {len(content)} chars")
            if "Internal Server Error" in content:
                print("RESULT: Still getting Internal Server Error")
            elif "System Error" in content:
                print("RESULT: Still getting System Error")
            else:
                print("RESULT: Page seems valid!")
                print(content[:500])
        except Exception as e:
            print(f"Navigation failed: {e}")

        try:
            await browser.close()
        except Exception:
            pass


asyncio.run(main())
