#!/usr/bin/env python3
"""Diagnostic: check all pages/tabs and their URLs."""
import asyncio
import sys
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        for i, ctx in enumerate(browser.contexts):
            print(f"Context {i}:")
            for j, page in enumerate(ctx.pages):
                print(f"  Page {j}: {page.url}")
                try:
                    title = await page.title()
                    print(f"    Title: {title}")
                except Exception as e:
                    print(f"    Title error: {e}")
        await browser.close()

asyncio.run(main())
