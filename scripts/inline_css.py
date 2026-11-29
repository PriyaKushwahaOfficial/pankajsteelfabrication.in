"""Inline style.css into every HTML file to remove the render-blocking
request flagged by PageSpeed Insights. The file stays on disk for reference."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(
    r'<link\b[^>]*rel="stylesheet"[^>]*href="([^"]*style\.css)"[^>]*>', re.I)
LINK_RE2 = re.compile(
    r'<link\b[^>]*href="([^"]*style\.css)"[^>]*rel="stylesheet"[^>]*>', re.I)

css_cache = {}

def main():
    files = [ROOT / "index.html", ROOT / "about.html"]
    for d in sorted(ROOT.iterdir()):
        if d.is_dir() and (d / "index.html").exists():
            files.append(d / "index.html")

    for f in files:
        html = f.read_text(encoding="utf-8")
        m = LINK_RE.search(html) or LINK_RE2.search(html)
        if not m:
            print("no link found:", f.relative_to(ROOT))
            continue
        href = m.group(1)
        css_path = (f.parent / href).resolve()
        if css_path not in css_cache:
            css_cache[css_path] = css_path.read_text(encoding="utf-8")
        css = css_cache[css_path]
        inline = "<style>\n" + css + "\n</style>"
        html = html[: m.start()] + inline + html[m.end():]
        f.write_text(html, encoding="utf-8")
        print("inlined", f.relative_to(ROOT), f"({len(css)//1024}KB css)")


if __name__ == "__main__":
    main()
