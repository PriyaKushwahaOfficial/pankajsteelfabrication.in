"""Self-host the Spartan variable font: removes the Google Fonts
third-party request and guarantees the font is ready before first paint
(no more CLS). Replaces the Google Fonts <link>/<noscript> tags in every page."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

UNICODE_RANGE = ("U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, "
                 "U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, "
                 "U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD")

PRELOAD_RE = re.compile(
    r'\s*<link rel="preload" href="https://fonts\.googleapis\.com/css2\?[^"]*"[^>]*>')
NOSCRIPT_RE = re.compile(
    r'\s*<noscript>\s*<link rel="stylesheet" href="https://fonts\.googleapis\.com[^"]*">\s*</noscript>')


def font_block(prefix: str) -> str:
    return (
        f'\n  <link rel="preload" href="{prefix}fonts/spartan.woff2" as="font" '
        f'type="font/woff2" crossorigin />\n'
        f'  <style>\n'
        f"    @font-face {{\n"
        f"      font-family: 'Spartan';\n"
        f"      font-style: normal;\n"
        f"      font-weight: 400 700;\n"
        f"      font-display: optional;\n"
        f"      src: url({prefix}fonts/spartan.woff2) format('woff2');\n"
        f"      unicode-range: {UNICODE_RANGE};\n"
        f"    }}\n"
        f"  </style>"
    )


def process(path: Path) -> None:
    html = path.read_text(encoding="utf-8")
    prefix = "" if path.parent == ROOT else "../"
    new, n1 = PRELOAD_RE.subn("", html, count=1)
    new, n2 = NOSCRIPT_RE.subn("", new, count=1)
    if "spartan.woff2" in new:
        print("already has font:", path.relative_to(ROOT))
        return
    # insert self-hosted font block right after <head ...>
    m = re.search(r"<head[^>]*>", new)
    new = new[: m.end()] + font_block(prefix) + new[m.end():]
    path.write_text(new, encoding="utf-8")
    print("self-hosted fonts:", path.relative_to(ROOT))


def main():
    files = [ROOT / "index.html", ROOT / "about.html"]
    for d in sorted(ROOT.iterdir()):
        if d.is_dir() and (d / "index.html").exists():
            files.append(d / "index.html")
    for f in files:
        process(f)


if __name__ == "__main__":
    main()
