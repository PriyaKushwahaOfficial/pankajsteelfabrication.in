"""Re-sync the inlined <style> block (the one containing the site CSS)
with the current style.css in every HTML file."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "style.css").read_text(encoding="utf-8")

# The inlined block is the <style> whose content starts with the
# FONT IMPORTS banner comment from style.css.
BLOCK_RE = re.compile(r"<style>\s*/\* =+\s*FONT IMPORTS.*?</style>", re.S)


def process(path: Path) -> None:
    html = path.read_text(encoding="utf-8")
    new, n = BLOCK_RE.subn("<style>\n" + CSS + "\n</style>", html, count=1)
    if n:
        path.write_text(new, encoding="utf-8")
        print("resynced", path.relative_to(ROOT))
    else:
        print("NO BLOCK:", path.relative_to(ROOT))


def main():
    files = [ROOT / "index.html", ROOT / "about.html"]
    for d in sorted(ROOT.iterdir()):
        if d.is_dir() and (d / "index.html").exists():
            files.append(d / "index.html")
    for f in files:
        process(f)


if __name__ == "__main__":
    main()
