#!/usr/bin/env python3
"""
Agent 1 (v2): Live Navigation & Comprehensive Dump
Starts from current signed-in page, clicks top bar tabs, dumps fully-rendered iframes.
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
    print(f"  [warn] mask still present after {timeout_ms}ms")
    return False


async def wait_for_extjs(page, timeout_ms=60000):
    """Wait for ExtJS components to render (role=tab or uft-id elements)."""
    waited = 0
    while waited < timeout_ms:
        try:
            tabs = page.locator("[role=tab]")
            if await tabs.count() > 0:
                return True
            uft = page.locator("[class*='uft-id-']")
            if await uft.count() > 0:
                return True
        except Exception:
            pass
        await page.wait_for_timeout(1000)
        waited += 1000
    print(f"  [warn] ExtJS not fully rendered after {timeout_ms}ms")
    return False


async def get_top_bar_items(page):
    """Extract top bar navigation items."""
    items = []
    selectors = ["[role=tab]", "a.x-tab", "div.x-tab", "a.menu-item", "div.menu-item"]
    seen = set()
    for sel in selectors:
        try:
            els = page.locator(sel)
            n = await els.count()
            for i in range(n):
                el = els.nth(i)
                try:
                    label = (await el.inner_text() or "").strip()
                except Exception:
                    label = ""
                if not label or label in seen:
                    continue
                seen.add(label)
                try:
                    href = await el.get_attribute("href")
                except Exception:
                    href = None
                try:
                    tooltip = await el.get_attribute("data-qtip")
                except Exception:
                    tooltip = None
                try:
                    cls = await el.get_attribute("class")
                except Exception:
                    cls = None
                try:
                    name = await el.get_attribute("name")
                except Exception:
                    name = None
                items.append({
                    "label": label,
                    "href": href,
                    "tooltip": tooltip,
                    "class": cls,
                    "name": name,
                    "selector": sel,
                    "index": i,
                })
        except Exception as exc:
            print(f"  [warn] selector {sel} failed: {exc}")
    return items


async def detect_iframes(page):
    """Detect all iframes on the current page."""
    iframes = []
    try:
        frame_els = page.locator("iframe")
        n = await frame_els.count()
        for i in range(n):
            el = frame_els.nth(i)
            try:
                src = await el.get_attribute("src") or ""
            except Exception:
                src = ""
            try:
                fid = await el.get_attribute("id") or ""
            except Exception:
                fid = ""
            try:
                fname = await el.get_attribute("name") or ""
            except Exception:
                fname = ""
            iframes.append({
                "index": i,
                "src": src,
                "id": fid,
                "name": fname,
                "has_sfn": "SYSTEM_FUNCTION_NAME" in src,
            })
    except Exception as exc:
        print(f"  [warn] iframe detection failed: {exc}")
    return iframes


async def dump_all_frames(page, label):
    """Dump full HTML of all frames on the page."""
    results = []
    for frame in page.frames:
        try:
            content = await frame.content()
            url = frame.url
            frame_sfn = "unknown"
            if "SYSTEM_FUNCTION_NAME=" in url:
                m = re.search(r'SYSTEM_FUNCTION_NAME=([^&]+)', url)
                if m:
                    frame_sfn = m.group(1)
            safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in (frame_sfn or "unknown"))
            fname = SCREENS_DIR / f"{safe_name}.html"
            fname.write_text(content, encoding="utf-8")
            results.append({
                "sfn": frame_sfn,
                "url": url,
                "html_file": fname.name,
                "content_length": len(content),
            })
            print(f"  dumped frame: {frame_sfn} -> {fname.name} ({len(content)} chars)")
        except Exception as exc:
            print(f"  [warn] dump frame failed: {exc}")
    return results


async def click_tab_by_label(page, label):
    """Click a top bar tab by its label."""
    tabs = page.get_by_role("tab", name=label)
    n = await tabs.count()
    if n > 0:
        await tabs.first.click(timeout=15000)
        await page.wait_for_timeout(8000)
        await wait_for_mask_clear(page)
        await wait_for_extjs(page)
        return True
    return False


async def main():
    print("=" * 60)
    print("Agent 1 v2: EAM Live Navigation & Dump")
    print("=" * 60)

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        print(f"Connected. Current URL: {page.url}")
        await page.wait_for_timeout(5000)
        await wait_for_mask_clear(page)
        await wait_for_extjs(page)

        # 1. Map top bar on COMMON
        print("\n--- Mapping top bar on COMMON ---")
        top_bar = await get_top_bar_items(page)
        print(f"Found {len(top_bar)} top bar items")
        for item in top_bar:
            print(f"  - {item['label'][:60]} (qtip={item['tooltip']}, class={item['class']})")

        top_html = await page.content()
        (SCREENS_DIR / "top_level_COMMON.html").write_text(top_html, encoding="utf-8")

        # 2. Navigate to each top bar tab and dump
        screens = []
        all_iframes = []

        # Known EAM screen labels to try
        known_labels = ["Assets", "Work Orders", "Parts", "Common", "Home"]

        for label in known_labels:
            print(f"\n--- Navigating to tab: {label} ---")
            success = await click_tab_by_label(page, label)
            if not success:
                print(f"  Tab '{label}' not found, skipping")
                continue

            print(f"  URL after navigate: {page.url}")

            # Re-detect top bar on this screen
            screen_tabs = await get_top_bar_items(page)
            print(f"  Top bar items on this screen: {len(screen_tabs)}")

            # Detect iframes
            iframes = await detect_iframes(page)
            print(f"  Iframes: {len(iframes)}")
            for iframe in iframes:
                print(f"    - sfn={iframe['has_sfn']} src={iframe['src'][:80]} id={iframe['id']} name={iframe['name']}")

            # Dump frame HTML
            frame_dumps = await dump_all_frames(page, label)

            screens.append({
                "name": label,
                "url": page.url,
                "top_bar_tabs": screen_tabs,
                "iframes": iframes,
                "frame_dumps": frame_dumps,
            })
            all_iframes.extend(iframes)

            # Navigate back to COMMON for next tab
            print("  Returning to COMMON...")
            await click_tab_by_label(page, "Common")

        # 3. Build navigation_dump.json
        dump = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "environment": "TST",
            "tenant": "QVMKX1703101517_TST",
            "cdp_endpoint": CDP_ENDPOINT,
            "top_bar": top_bar,
            "screens": screens,
            "iframes": all_iframes,
        }

        dump_path = OUT_DIR / "navigation_dump.json"
        dump_path.write_text(json.dumps(dump, indent=2), encoding="utf-8")
        print(f"\n{'=' * 60}")
        print(f"Agent 1 v2 Complete")
        print(f"  Top bar items: {len(top_bar)}")
        print(f"  Screens navigated: {len(screens)}")
        print(f"  Total iframes: {len(all_iframes)}")
        print(f"  Dump written to: {dump_path}")
        print(f"{'=' * 60}")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
