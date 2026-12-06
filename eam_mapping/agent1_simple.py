#!/usr/bin/env python3
"""
Agent 1 (simple): Just introspect the current EAM page state over CDP.
No clicking, no waiting — just report what's there right now.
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


async def main():
    report = {
        'timestamp': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'cdp_endpoint': CDP_ENDPOINT,
        'page': {},
        'frames': [],
        'tabs': [],
        'errors': [],
    }

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        pages = ctx.pages
        page = pages[0] if pages else await ctx.new_page()

        try:
            report['page']['url'] = page.url
            report['page']['title'] = await page.title()
        except Exception as e:
            report['page']['error'] = str(e)
            print(f"Page info error: {e}")

        # List all frames
        print("=== Frames ===")
        for i, f in enumerate(page.frames):
            try:
                furl = f.url or ''
                fe = f.frame_element
                fid = await fe.get_attribute("id") if fe else None
                fname = await fe.get_attribute("name") if fe else None
                sfn = None
                m = re.search(r'SYSTEM_FUNCTION_NAME=([A-Za-z0-9_]+)', furl)
                if m:
                    sfn = m.group(1)
                entry = {
                    'index': i,
                    'url': furl,
                    'sfn': sfn,
                    'id': fid,
                    'name': fname,
                    'is_main': furl == page.url,
                }
                report['frames'].append(entry)
                print(f"  Frame {i}: sfn={sfn} url={furl[:120]} id={fid} name={fname}")
            except Exception as e:
                print(f"  Frame {i}: ERROR {e}")

        # List tabs
        print("\n=== Tabs ===")
        try:
            tabs = page.get_by_role("tab")
            tc = await tabs.count()
            print(f"  Tab count: {tc}")
            for i in range(tc):
                try:
                    tab = tabs.nth(i)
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
                    report['tabs'].append(entry)
                    print(f"  Tab {i}: {label!r} name={name!r} tooltip={tooltip!r} visible={visible}")
                except Exception as e:
                    print(f"  Tab {i}: ERROR {e}")
        except Exception as e:
            report['errors'].append(f"Tab listing failed: {e}")
            print(f"Tab listing failed: {e}")

        # Dump main page HTML
        try:
            content = await page.content()
            (SCREENS_DIR / "current_main.html").write_text(content, encoding='utf-8')
            print(f"\nDumped main page HTML: {len(content)} chars")
        except Exception as e:
            report['errors'].append(f"Main page dump failed: {e}")
            print(f"Main page dump failed: {e}")

        # Dump each frame HTML
        for i, f in enumerate(page.frames):
            furl = f.url or ''
            if furl == page.url:
                continue
            try:
                content = await f.content()
                sfn = None
                m = re.search(r'SYSTEM_FUNCTION_NAME=([A-Za-z0-9_]+)', furl)
                if m:
                    sfn = m.group(1)
                safe = re.sub(r'[^A-Za-z0-9_.-]', '_', sfn or f'frame_{i}')
                fname = f"screens/{safe}_frame.html"
                (SCREENS_DIR / fname).write_text(content, encoding='utf-8')
                print(f"Dumped frame {i} (sfn={sfn}): {fname} ({len(content)} chars)")
            except Exception as e:
                print(f"Frame {i} dump failed: {e}")

        try:
            await browser.close()
        except Exception:
            pass

    # Write report
    dump_path = OUT_DIR / "navigation_dump.json"
    dump_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f"\n=== REPORT ===")
    print(f"Page URL: {report['page'].get('url')}")
    print(f"Frames: {len(report['frames'])}")
    print(f"Tabs: {len(report['tabs'])}")
    print(f"Errors: {len(report['errors'])}")
    print(f"Written: {dump_path}")


asyncio.run(main())
