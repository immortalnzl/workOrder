#!/usr/bin/env python3
"""
Step A: Verify environment over CDP.
Connect to existing signed-in EAM page, print URL/title, check tenant/environment
indicators (cookies, localStorage, page text) for PRD vs TST.
"""
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/home/kasm-user/Documents/workOrder/eam_mapping/.venv/lib/python3.12/site-packages")

from playwright.async_api import async_playwright

CDP_ENDPOINT = "http://localhost:9222"
OUT_DIR = Path("/home/kasm-user/Documents/workOrder/eam_mapping")
SCREENS_DIR = OUT_DIR / "screens"
SCREENS_DIR.mkdir(parents=True, exist_ok=True)


async def clean_text(t):
    return re.sub(r"\s+", " ", (t or "").strip())


async def main():
    report = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cdp_endpoint": CDP_ENDPOINT,
    }

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_ENDPOINT)
        contexts = browser.contexts
        print(f"Contexts: {len(contexts)}")
        ctx = contexts[0] if contexts else await browser.new_context()
        pages = ctx.pages
        page = pages[0] if pages else await ctx.new_page()
        await page.wait_for_load_state("domcontentloaded")

        # Step A: URL + title
        url = page.url
        title = await page.title()
        report["page"] = {"url": url, "title": title}
        print(f"URL: {url}")
        print(f"Title: {title}")

        # Check signed-in EAM shell
        is_common = "/web/base/COMMON" in url
        print(f"On COMMON shell: {is_common}")
        report["on_common_shell"] = is_common

        # Cookies
        cookies = await ctx.cookies()
        cookie_json = json.dumps(cookies)
        report["cookie_count"] = len(cookies)
        print(f"Cookie count: {len(cookies)}")

        # localStorage via page eval
        try:
            local_storage = await page.evaluate("() => { const o={}; for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);o[k]=localStorage.getItem(k);} return o; }")
        except Exception as e:
            local_storage = {"error": str(e)}
        report["local_storage"] = local_storage
        print(f"localStorage keys: {list(local_storage.keys()) if isinstance(local_storage, dict) else local_storage}")

        # Combine all text sources to hunt for tenant/env indicator
        haystack_parts = [url, title, cookie_json, json.dumps(local_storage)]
        try:
            body_text = await page.inner_text("body")
            haystack_parts.append(body_text)
        except Exception as e:
            print(f"body text read error: {e}")
        haystack = "\n".join(haystack_parts)

        env_indicators = {}
        for token in ["PRD", "TST", "QVMKX1703101517_PRD", "QVMKX1703101517_TST", "QVMKX1703101517"]:
            env_indicators[token] = token in haystack
        report["env_indicators"] = env_indicators
        print(f"Env indicators: {env_indicators}")

        # Determine environment
        environment = "PRD" if ("QVMKX1703101517_PRD" in haystack or ("PRD" in haystack and "TST" not in haystack)) else ("TST" if "QVMKX1703101517_TST" in haystack else "UNKNOWN")
        report["environment_detected"] = environment
        print(f"DETECTED ENVIRONMENT: {environment}")

        # Tenant
        m = re.search(r'(QVMKX1703101517_(?:PRD|TST))', haystack)
        tenant = m.group(1) if m else None
        report["tenant_detected"] = tenant
        print(f"TENANT: {tenant}")

        # Dump top-level page HTML
        content = await page.content()
        (SCREENS_DIR / "top_level.html").write_text(content, encoding="utf-8")
        print(f"Dumped top-level HTML: {len(content)} chars -> screens/top_level.html")
        report["top_level_html_chars"] = len(content)

        # Keep page/context for further use: return them via a global is not possible,
        # so instead write a small marker. We close here; navigation happens in next script.
        try:
            await browser.close()
        except Exception:
            pass

    (OUT_DIR / "env_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nEnv report written to {OUT_DIR / 'env_report.json'}")

    # Sanity: require signed-in EAM shell
    assert is_common, "Not on the EAM COMMON shell — cannot proceed"
    assert environment != "UNKNOWN", "Could not confirm environment — cannot proceed"
    print("\nENVIRONMENT CONFIRMED. Proceed to navigation mapping.")


if __name__ == "__main__":
    asyncio.run(main())
