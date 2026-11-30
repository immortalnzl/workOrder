"""Launch Playwright Codegen to interactively map page locators."""

import argparse
import subprocess
import sys

from browser_automation.scrape import validate_url


def build_command(url):
    return [
        sys.executable,
        "-m",
        "playwright",
        "codegen",
        "--target=python",
        "--browser=chromium",
        url,
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Open Playwright Codegen to interactively map webpage locators."
    )
    parser.add_argument("url", type=validate_url, help="Target http(s) URL.")
    args = parser.parse_args(argv)

    try:
        return subprocess.run(build_command(args.url), check=False).returncode
    except OSError as error:
        print(f"Could not start Playwright Codegen: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
