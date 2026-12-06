#!/usr/bin/env python3
"""
Agent 1: Live Navigation & Comprehensive Dump
Connects to CDP at http://localhost:9222, reuses the existing signed-in EAM session.
Dumps top-bar navigation, all screens, and all iframe HTML to files.
"""
import asyncio
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")

from playwright.async_api import async_playwright

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"
SCREENS_DIR.mkdir(parents=True, exist_ok=True)

CDP_ENDPOINT = "http://localhost:9222"


async def get_text_safe(locator):
    try:
        return (await locator.inner_text(timeout=3000)).strip()
    except Exception:
        return ""


async def get_attr_safe(locator, attr):
    try:
        return await locator.get_attribute(attr, timeout=3000)
    except Exception:
        return None


async def wait_for_tabs(page, timeout_ms=120000):
    """Poll until at least one role=tab is visible."""
    waited = 0
    while waited < timeout_ms:
        try:
            tabs = page.locator("[role=tab]")
            n = await tabs.count()
            if n > 0:
                for i in range(n):
                    if await tabs.nth(i).is_visible():
                        return tabs
        except Exception:
            pass
        await page.wait_for_timeout(3000)
        waited += 3000
    return None


async def check_page_healthy(page):
    """Return True if the page is not an error page."""
    try:
        title = await page.title()
        body_text = await page.locator("body").inner_text(timeout=3000)
        if "Internal Server Error" in body_text or "System Error" in str(title):
            return False
        if len(await page.content()) < 2000:
            return False
        return True
    except Exception:
        return False


async def wait_for_mask_clear(page, timeout_ms=60000):
    """Wait for ExtJS loading mask to disappear."""
    waited = 0
    while waited < timeout_ms:
        try:
            masks = page.locator('div.x-mask:visible')
            if await masks.count() == 0:
                return
        except Exception:
            return
        await page.wait_for_timeout(500)
        waited += 500
    print(f"  Warning: mask still present after {timeout_ms}ms")


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. Current URL: {page.url}")

        # Go to COMMON first
        print("Navigating to COMMON...")
        await page.goto(
            "https://se2.eam.hxgnsmartcloud.com/web/base/COMMON",
            wait_until="domcontentloaded",
        )

        # Wait for page to be healthy (not an error page)
        print("Waiting for EAM shell to load (not an error page)...")
        waited = 0
        healthy = False
        while waited < 120000:
            if await check_page_healthy(page):
                healthy = True
                break
            title = await page.title()
            print(f"  ...{waited}s (title={title!r}, healthy={await check_page_healthy(page)})")
            await page.wait_for_timeout(5000)
            waited += 5000

        if not healthy:
            print("EAM shell did not become healthy — still showing error page.")
            html = await page.content()
            (SCREENS_DIR / "error_page.html").write_text(html, encoding="utf-8")
            await browser.close()
            return

        print("EAM shell is healthy!")

        dump = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cdp_endpoint": CDP_ENDPOINT,
            "top_bar": [],
            "screens": [],
            "iframes": [],
        }

        # === 1. Wait for and map top bar navigation ===
        print("\n--- Waiting for top bar tabs ---")
        tabs = await wait_for_tabs(page)
        if tabs is None:
            print("  No tabs appeared")
        else:
            n = await tabs.count()
            print(f"  Found {n} role=tab elements")
            seen_labels = set()
            for i in range(n):
                el = tabs.nth(i)
                label = await get_text_safe(el)
                name = await get_attr_safe(el, "name")
                tooltip = await get_attr_safe(el, "data-qtip")
                cls = await get_attr_safe(el, "class")
                if not label or label in seen_labels:
                    continue
                seen_labels.add(label)
                item = {
                    "label": label,
                    "name": name,
                    "tooltip": tooltip,
                    "class": cls,
                    "selector": "[role=tab]",
                }
                dump["top_bar"].append(item)
                print(f"  TAB: {label!r} (name={name}, tooltip={tooltip})")

        # === 2. Dump top-level page HTML ===
        top_html = await page.content()
        (SCREENS_DIR / "top_level.html").write_text(top_html, encoding="utf-8")
        print(f"\nTop-level HTML saved ({len(top_html)} bytes)")

        # === 3. Detect all frames ===
        print("\n--- Detecting frames ---")
        iframe_infos = []
        frames = page.frames
        for f in frames:
            src = f.url
            print(f"  Frame: {src[:120]}")
            m = re.search(r"SYSTEM_FUNCTION_NAME=([A-Z0-9]+)", src)
            sfn = m.group(1) if m else ("top_level" if src == page.url else "unknown")
            info = {"sfn": sfn, "src": src, "is_top_level": src == page.url}
            iframe_infos.append(info)
            try:
                frame_html = await f.content()
                fname = f"frame_{sfn}.html"
                (SCREENS_DIR / fname).write_text(frame_html, encoding="utf-8")
                info["html_file"] = fname
                info["html_bytes"] = len(frame_html)
                print(f"    Dumped {fname} ({len(frame_html)} bytes)")
            except Exception as e:
                print(f"    Could not dump frame HTML: {e}")
        dump["iframes"] = iframe_infos

        # === 4. Navigate to each known screen ===
        print("\n--- Navigating to known screens ---")
        known_screens = [
            ("Work Orders", "WSJOBS"),
            ("Assets", "OSOBJA"),
        ]

        for screen_name, sfn in known_screens:
            try:
                print(f"\n  Looking for {screen_name} tab...")
                tab = page.get_by_role("tab", name=screen_name)
                cnt = await tab.count()
                if cnt == 0:
                    print(f"    {screen_name} tab not found")
                    continue
                visible = await tab.first.is_visible()
                if not visible:
                    print(f"    {screen_name} tab not visible")
                    continue
                # Wait for ExtJS loading mask to clear before clicking
                await wait_for_mask_clear(page)
                try:
                    await tab.first.click(timeout=30000)
                except Exception:
                    try:
                        await tab.first.click(timeout=30000, force=True)
                    except Exception as e:
                        print(f"    Click failed for {screen_name}: {e}")
                        continue
                await page.wait_for_timeout(8000)
                await wait_for_mask_clear(page)

                cur_url = page.url
                print(f"    Navigated to: {cur_url[:120]}")

                screen_frame = None
                for f in page.frames:
                    if sfn and f"SYSTEM_FUNCTION_NAME={sfn}" in f.url:
                        screen_frame = f
                        break

                if screen_frame:
                    try:
                        frame_html = await screen_frame.content()
                        fname = f"screen_{sfn}.html"
                        (SCREENS_DIR / fname).write_text(frame_html, encoding="utf-8")
                        dump["screens"].append({
                            "name": screen_name,
                            "url": cur_url,
                            "sfn": sfn,
                            "html_file": fname,
                            "html_bytes": len(frame_html),
                        })
                        print(f"    Dumped {fname} ({len(frame_html)} bytes)")
                    except Exception as e:
                        print(f"    Could not dump screen HTML: {e}")

                await page.goto(
                    "https://se2.eam.hxgnsmartcloud.com/web/base/COMMON",
                    wait_until="domcontentloaded",
                )
                await page.wait_for_timeout(3000)
            except Exception as e:
                print(f"    Error navigating to {screen_name}: {e}")

        # === 5. Save navigation_dump.json ===
        dump["iframes"] = iframe_infos
        (OUT_DIR / "navigation_dump.json").write_text(
            json.dumps(dump, indent=2), encoding="utf-8"
        )
        print(f"\n=== DUMP COMPLETE ===")
        print(f"Top-bar items: {len(dump['top_bar'])}")
        print(f"Screens: {len(dump['screens'])}")
        print(f"IFrames: {len(dump['iframes'])}")
        print(f"Output: {OUT_DIR / 'navigation_dump.json'}")

        await browser.close()


asyncio.run(main())
