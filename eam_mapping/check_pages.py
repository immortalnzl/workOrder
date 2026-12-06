#!/usr/bin/env python3
"""Check all CDP pages and their URLs."""
import asyncio
import sys
sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        print(f"Contexts: {len(browser.contexts)}")
        for i, ctx in enumerate(browser.contexts):
            pages = ctx.pages
            print(f"  Context {i}: {len(pages)} pages")
            for j, page in enumerate(pages):
                print(f"    Page {j}: {page.url[:140]}")
                try:
                    title = await page.title()
                    print(f"      Title: {title[:80]}")
                except Exception:
                    print(f"      Title: (could not read)")
        await browser.close()

asyncio.run(main())
