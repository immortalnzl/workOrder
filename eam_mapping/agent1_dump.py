#!/usr/bin/env python3
"""
Agent 1: Live Navigation & Comprehensive Dump for EAM Application Mapping.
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


async def clean_text(t):
    return re.sub(r'\s+', ' ', (t or '').strip())


async def safe_click(tab, page):
    """Click a tab, waiting for mask to clear. Returns True on success."""
    try:
        await tab.click(timeout=15000)
        await page.wait_for_timeout(8000)
        # Wait for mask to clear
        waited = 0
        while waited < 40000:
            try:
                masks = page.locator('div.x-mask:visible')
                if await masks.count() == 0:
                    break
            except Exception:
                break
            await page.wait_for_timeout(500)
            waited += 500
        await page.wait_for_timeout(2000)
        return True
    except Exception as e:
        print(f"    Click failed: {e}")
        return False


async def main():
    dump = {
        'timestamp': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'cdp_endpoint': CDP_ENDPOINT,
        'top_bar': [],
        'screens': [],
        'iframes': [],
        'errors': [],
    }

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        pages = ctx.pages
        page = pages[0] if pages else await ctx.new_page()

        print(f"Connected. Current URL: {page.url}")

        # Wait briefly for top bar tabs
        print("Waiting for top bar tabs (up to 60s)...")
        tabs_locator = page.get_by_role("tab")
        waited = 0
        tab_count = 0
        while waited < 60:
            try:
                tab_count = await tabs_locator.count()
                if tab_count > 0:
                    # Verify at least one visible
                    for i in range(tab_count):
                        try:
                            if await tabs_locator.nth(i).is_visible():
                                print(f"  Found {tab_count} top bar tabs")
                                break
                        except Exception:
                            pass
                    if tab_count > 0:
                        break
            except Exception:
                pass
            await page.wait_for_timeout(5000)
            waited += 5

        if tab_count == 0:
            dump['errors'].append("No top bar tabs found")
            print("No top bar tabs found")
        else:
            # Map top bar tabs (read-only, no navigation yet)
            for i in range(tab_count):
                try:
                    tab = tabs_locator.nth(i)
                    name = await tab.get_attribute("name")
                    label = await tab.inner_text()
                    tooltip = await tab.get_attribute("data-qtip")
                    cls = await tab.get_attribute("class")
                    visible = await tab.is_visible()
                    entry = {
                        'index': i,
                        'label': clean_text(label),
                        'name': name,
                        'tooltip': tooltip,
                        'class': cls,
                        'visible': visible,
                    }
                    dump['top_bar'].append(entry)
                    print(f"  Top tab [{i}]: {label!r} name={name!r} tooltip={tooltip!r}")
                except Exception as e:
                    dump['top_bar'].append({'index': i, 'error': str(e)})
                    print(f"  Top tab [{i}]: ERROR {e}")

            # --- Navigate to each top-level screen ---
            for tb in dump['top_bar']:
                label = tb.get('label', '')
                if not label:
                    continue

                print(f"\n=== Navigating to: {label} ===")
                try:
                    # Re-locate the tab (stale after navigation)
                    tab = page.get_by_role("tab", name=label)
                    tc = await tab.count()
                    if tc == 0:
                        print(f"  Tab '{label}' not found, skipping")
                        continue
                    if not await tab.first.is_visible():
                        print(f"  Tab '{label}' not visible, skipping")
                        continue

                    ok = await safe_click(tab.first, page)
                    if not ok:
                        print(f"  Click failed for '{label}', skipping")
                        continue

                    current_url = page.url
                    print(f"  At: {current_url[:120]}")

                    sfn = None
                    m = re.search(r'SYSTEM_FUNCTION_NAME=([A-Za-z0-9_]+)', current_url)
                    if m:
                        sfn = m.group(1)

                    try:
                        title = await page.title()
                    except Exception:
                        title = ""

                    screen_entry = {
                        'name': label,
                        'url': current_url,
                        'sfn': sfn,
                        'title': clean_text(title),
                        'navigated_from': 'top_bar',
                        'iframes': [],
                    }

                    # Detect iframes
                    print(f"  Detecting iframes...")
                    frames = page.frames
                    iframe_idx = 0
                    for f in frames:
                        furl = f.url or ''
                        if furl == current_url:
                            continue
                        iframe_idx += 1
                        fid = None
                        fname = None
                        try:
                            fe = f.frame_element
                            if fe:
                                fid = await fe.get_attribute("id")
                                fname = await fe.get_attribute("name")
                        except Exception:
                            pass

                        fsfn = None
                        m2 = re.search(r'SYSTEM_FUNCTION_NAME=([A-Za-z0-9_]+)', furl)
                        if m2:
                            fsfn = m2.group(1)

                        safe_name = re.sub(r'[^A-Za-z0-9_.-]', '_', (fsfn or f'frame_{iframe_idx}'))
                        html_file = f"{safe_name}_frame.html"
                        html_path = SCREENS_DIR / html_file
                        try:
                            content = await f.content()
                            html_path.write_text(content, encoding='utf-8')
                            print(f"    Iframe {iframe_idx}: sfn={fsfn} -> {html_file} ({len(content)} chars)")
                        except Exception as e:
                            print(f"    Iframe {iframe_idx}: HTML dump failed: {e}")
                            content = ""
                            html_file = None

                        iframe_entry = {
                            'index': iframe_idx,
                            'sfn': fsfn,
                            'src': furl,
                            'id': fid,
                            'name': fname,
                            'html_file': html_file,
                        }
                        screen_entry['iframes'].append(iframe_entry)
                        dump['iframes'].append({
                            'screen': label,
                            **iframe_entry,
                        })

                    # Dump top-level HTML
                    safe_screen = re.sub(r'[^A-Za-z0-9_.-]', '_', label)
                    tl_file = f"{safe_screen}_top_level.html"
                    try:
                        tl_content = await page.content()
                        (SCREENS_DIR / tl_file).write_text(tl_content, encoding='utf-8')
                        screen_entry['top_level_html_file'] = tl_file
                        print(f"  Top-level HTML: {tl_file} ({len(tl_content)} chars)")
                    except Exception as e:
                        print(f"  Top-level HTML dump failed: {e}")

                    dump['screens'].append(screen_entry)

                except Exception as e:
                    err = f"Navigation to '{label}' failed: {e}"
                    dump['errors'].append(err)
                    print(f"  {err}")

        # Dump initial page too
        try:
            content = await page.content()
            (SCREENS_DIR / "current_page.html").write_text(content, encoding='utf-8')
            print(f"\nDumped current page: screens/current_page.html ({len(content)} chars)")
        except Exception as e:
            print(f"Current page dump failed: {e}")

        try:
            await browser.close()
        except Exception:
            pass

    dump_path = OUT_DIR / "navigation_dump.json"
    dump_path.write_text(json.dumps(dump, indent=2), encoding='utf-8')
    print(f"\n=== DUMP COMPLETE ===")
    print(f"Top bar items: {len(dump['top_bar'])}")
    print(f"Screens: {len(dump['screens'])}")
    print(f"Iframes: {len(dump['iframes'])}")
    print(f"Errors: {len(dump['errors'])}")
    print(f"Written: {dump_path}")
    for e in dump['errors']:
        print(f"  ERROR: {e}")


asyncio.run(main())
