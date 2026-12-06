#!/usr/bin/env python3
"""
Agent 1: Live Navigation & Comprehensive Dump (v3)
Clicks top bar tabs to navigate (EAM uses ExtJS, goto redirects).
Handles TargetClosedError by reconnecting.
"""
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/browser_automation")

from playwright.async_api import async_playwright

OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"
SCREENS_DIR.mkdir(parents=True, exist_ok=True)

CDP_ENDPOINT = "http://localhost:9222"


async def wait_for_mask_clear(page, timeout_ms=60000):
    waited = 0
    while waited < timeout_ms:
        try:
            masks = page.locator('div.x-mask:visible')
            if await masks.count() == 0:
                return True
        except Exception:
            return True
        await page.wait_for_timeout(500)
        waited += 500
    return False


async def wait_for_child_frames(page, timeout_ms=30000, min_count=1):
    """Wait for child iframes to appear (ExtJS creates them dynamically)."""
    waited = 0
    stable_since = 0
    prev_count = 0
    while waited < timeout_ms:
        child_frames = [f for f in page.frames if f.parent_frame is not None]
        count = len(child_frames)
        if count >= min_count and count == prev_count and prev_count > 0:
            stable_since += 500
            if stable_since >= 2000:
                return child_frames
        else:
            stable_since = 0
        prev_count = count
        await page.wait_for_timeout(500)
        waited += 500
    return [f for f in page.frames if f.parent_frame is not None]


def extract_sfn(url):
    m = re.search(r'SYSTEM_FUNCTION_NAME=([^&]+)', url)
    return m.group(1) if m else None


def safe_filename(name):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in name)


async def get_top_bar_items(page):
    items = []
    try:
        tabs = page.locator("[role=tab]")
        n = await tabs.count()
        for i in range(n):
            el = tabs.nth(i)
            try:
                label = (await el.inner_text()).strip()
            except Exception:
                label = ""
            if not label:
                continue
            try:
                cls = await el.get_attribute("class") or ""
            except Exception:
                cls = ""
            try:
                qtip = await el.get_attribute("data-qtip") or None
            except Exception:
                qtip = None
            items.append({"label": label, "class": cls, "tooltip": qtip, "index": i, "element": el})
        return items
    except Exception as exc:
        print(f"  [warn] top bar extraction failed: {exc}")
        return []


async def dump_all_frames(page, label):
    results = []
    for frame in page.frames:
        try:
            content = await frame.content()
            url = frame.url
            sfn = extract_sfn(url) or ("top_level" if not frame.parent_frame else "child_unknown")
            is_child = frame.parent_frame is not None
            fname = SCREENS_DIR / f"{safe_filename(sfn)}_{label}.html"
            fname.write_text(content, encoding="utf-8")
            results.append({
                "sfn": sfn,
                "url": url,
                "is_child_frame": is_child,
                "html_file": str(fname),
                "content_length": len(content),
            })
            print(f"    frame: {sfn} (child={is_child}) -> {fname.name} ({len(content)} chars)")
        except Exception as exc:
            print(f"    [warn] dump frame failed: {exc}")
    return results


async def connect_and_get_page(playwright):
    """Connect to CDP and return (browser, context, page)."""
    browser = await playwright.chromium.connect_over_cdp(CDP_ENDPOINT)
    ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
    pages = ctx.pages
    page = pages[0] if pages else await ctx.new_page()
    return browser, ctx, page


async def main():
    print("=" * 60)
    print("Agent 1: EAM Live Navigation & Dump (v3)")
    print("=" * 60)

    async with async_playwright() as p:
        browser, ctx, page = await connect_and_get_page(p)

        try:
            print(f"Connected. Current URL: {page.url}")
            # Ensure we're on COMMON page
            if "/web/base/COMMON" not in page.url:
                print("  Navigating to COMMON first...")
                await page.goto("https://se2.eam.hxgnsmartcloud.com/web/base/COMMON", wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(5000)
            await wait_for_mask_clear(page)

            # 1. Top bar on COMMON
            print("\n--- Mapping top bar on COMMON ---")
            top_bar_items = await get_top_bar_items(page)
            print(f"Top bar items: {len(top_bar_items)}")
            for item in top_bar_items:
                print(f"  - {item['label']}")

            # Dump top-level HTML
            top_html = await page.content()
            (SCREENS_DIR / "top_level.html").write_text(top_html, encoding="utf-8")
            print(f"  Dumped top_level.html ({len(top_html)} chars)")
            await dump_all_frames(page, "COMMON_top_level")

            # 2. Click each top bar tab to navigate
            screens = []
            for item in top_bar_items:
                label = item["label"]
                el = item["element"]
                print(f"\n--- Clicking tab: {label} ---")
                try:
                    await el.click(timeout=15000)
                    await page.wait_for_timeout(8000)
                    await wait_for_mask_clear(page)
                    await wait_for_child_frames(page, timeout_ms=30000, min_count=1)
                except Exception as exc:
                    print(f"  [error] click failed for {label}: {exc}")
                    # Try to reconnect
                    try:
                        await page.wait_for_timeout(2000)
                        print(f"  URL after click: {page.url}")
                    except Exception:
                        print(f"  Page closed, reconnecting...")
                        browser, ctx, page = await connect_and_get_page(p)
                        await page.wait_for_timeout(3000)
                        await wait_for_mask_clear(page)
                        continue

                print(f"  URL after click: {page.url}")

                # Re-extract top bar on this screen
                screen_tabs = await get_top_bar_items(page)
                print(f"  Top bar tabs on this screen: {len(screen_tabs)}")

                # Detect child frames
                child_frames = await wait_for_child_frames(page, timeout_ms=30000, min_count=0)
                print(f"  Child frames: {len(child_frames)}")

                # Dump all frames
                frame_dumps = await dump_all_frames(page, label.replace(" ", "_"))

                screens.append({
                    "name": label,
                    "page_url": page.url,
                    "sfn": extract_sfn(page.url) or label,
                    "top_bar_tabs": [{"label": t["label"], "class": t["class"][:60]} for t in screen_tabs],
                    "child_frame_count": len(child_frames),
                    "frame_dumps": frame_dumps,
                })

                # Wait a bit before next tab
                await page.wait_for_timeout(3000)

            # 3. Build navigation_dump.json
            dump = {
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "environment": "TST",
                "tenant": "QVMKX1703101517_TST",
                "cdp_endpoint": CDP_ENDPOINT,
                "top_bar": [{"label": t["label"], "class": t["class"], "tooltip": t["tooltip"], "index": t["index"]} for t in top_bar_items],
                "screens": screens,
            }

            dump_path = OUT_DIR / "navigation_dump.json"
            dump_json = json.dumps(dump, indent=2)
            dump_path.write_text(dump_json, encoding="utf-8")
            print(f"\n{'=' * 60}")
            print(f"Agent 1 Complete")
            print(f"  Top bar items: {len(top_bar_items)}")
            print(f"  Screens captured: {len(screens)}")
            for s in screens:
                print(f"    - {s['name']}: {s['child_frame_count']} child frames, {len(s['frame_dumps'])} frame dumps")
            print(f"  Dump written to: {dump_path} ({len(dump_json)} bytes)")
            print(f"{'=' * 60}")

        finally:
            try:
                await browser.close()
            except Exception:
                pass


if __name__ == "__main__":
    asyncio.run(main())
