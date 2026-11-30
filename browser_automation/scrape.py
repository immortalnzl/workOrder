"""Read and interact with a webpage using Playwright."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
import sys
from urllib.parse import urlparse


def validate_url(value):
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise argparse.ArgumentTypeError("URL must be an absolute http:// or https:// URL")
    return value


def parse_fill_action(value):
    selector, separator, text = value.partition("=")
    if not separator or not selector.strip():
        raise argparse.ArgumentTypeError("fill action must use SELECTOR=TEXT")
    return selector.strip(), text


def build_parser():
    parser = argparse.ArgumentParser(
        description="Open a webpage, perform optional selector-based actions, and print a JSON snapshot."
    )
    parser.add_argument(
        "--url",
        type=validate_url,
        default=os.environ.get("TARGET_URL"),
        help="Target http(s) URL (or set TARGET_URL).",
    )
    parser.add_argument(
        "--wait-for",
        action="append",
        default=[],
        metavar="SELECTOR",
        help="Wait for a visible element; may be supplied more than once.",
    )
    parser.add_argument(
        "--fill",
        action="append",
        type=parse_fill_action,
        default=[],
        metavar="SELECTOR=TEXT",
        help="Fill a visible input; may be supplied more than once.",
    )
    parser.add_argument(
        "--click",
        action="append",
        default=[],
        metavar="SELECTOR",
        help="Click a visible element; may be supplied more than once.",
    )
    parser.add_argument("--headed", action="store_true", help="Show the Chromium window.")
    parser.add_argument("--timeout-ms", type=int, default=30000)
    parser.add_argument("--max-text-chars", type=int, default=20000)
    parser.add_argument("--max-links", type=int, default=100)
    return parser


async def capture_page(args):
    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=not args.headed)
        try:
            page = await browser.new_page()
            page.set_default_timeout(args.timeout_ms)
            await page.goto(args.url, wait_until="domcontentloaded")

            for selector in args.wait_for:
                await page.locator(selector).wait_for(state="visible")
            for selector, text in args.fill:
                await page.locator(selector).fill(text)
            for selector in args.click:
                await page.locator(selector).click()

            title = await page.title()
            text = await page.locator("body").inner_text()
            links = await page.locator("a:visible").evaluate_all(
                """anchors => anchors.map(anchor => ({
                    text: (anchor.innerText || '').trim(),
                    href: anchor.href
                }))"""
            )
            return {
                "url": page.url,
                "title": title,
                "text": text[: args.max_text_chars],
                "text_truncated": len(text) > args.max_text_chars,
                "links": links[: args.max_links],
                "links_truncated": len(links) > args.max_links,
                "captured_at": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            await browser.close()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.url:
        parser.error("provide --url or set TARGET_URL")
    if args.timeout_ms < 1:
        parser.error("--timeout-ms must be greater than zero")
    if args.max_text_chars < 0 or args.max_links < 0:
        parser.error("--max-text-chars and --max-links cannot be negative")

    try:
        result = asyncio.run(capture_page(args))
    except Exception as error:
        print(f"Playwright task failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
