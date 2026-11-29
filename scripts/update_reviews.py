"""Fetch live Google rating + review count for the business profile and
write reviews.json for the homepage badge. Runs in GitHub Actions daily."""
import html as html_mod
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

G_PAGE_URL = "https://g.page/r/Cc1Ro2SpRTJpEBM"
OUT = Path(__file__).resolve().parent.parent / "reviews.json"

RATING_LINE = re.compile(r"^\s*([0-5](?:\.[0-9])?)\s*$")
PREVIEW_RE = re.compile(r"/maps/preview/place\?[^\"'\\ ]+")
COUNT_RE = re.compile(r'"([0-9][0-9,]*)\s+reviews?"')


def extract_rating(text):
    for line in text.splitlines():
        m = RATING_LINE.match(line.strip())
        if m:
            return m.group(1)
    return None


def extract_count(page):
    """Fetch the maps preview/place RPC embedded in the page and pull the
    authoritative 'N reviews' label from its payload."""
    content = page.content()
    m = PREVIEW_RE.search(content)
    if not m:
        return None
    url = "https://www.google.com" + html_mod.unescape(m.group(0))
    resp = page.request.get(url, headers={"Referer": page.url})
    if not resp.ok:
        return None
    cm = COUNT_RE.search(resp.text())
    return cm.group(1).replace(",", "") if cm else None


def main():
    rating = count = None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            locale="en-IN",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
        )
        page = ctx.new_page()
        page.goto(G_PAGE_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(6000)  # let the place card hydrate

        rating = extract_rating(page.inner_text("body"))
        try:
            count = extract_count(page)
        except Exception as e:  # noqa: BLE001
            print("preview fetch failed:", e, file=sys.stderr)

        print(f"rating={rating} count={count}")
        browser.close()

    if not (rating or count):
        print("Could not extract rating/count; keeping existing reviews.json")
        sys.exit(0)

    data = {
        "rating": rating,
        "count": count,
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    OUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("Wrote", OUT, data)


if __name__ == "__main__":
    main()
