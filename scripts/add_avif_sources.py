"""Add lossless AVIF <source> support across all pages.

- <picture> blocks with a webp <source>: insert an avif <source> before it.
- Bare <img> tags referencing .webp (src or srcset): wrap in <picture>
  with an avif <source> mirroring srcset/sizes; the original webp stays
  as the fallback, so nothing changes visually or for old browsers.
- First gallery image on each product page becomes eager + fetchpriority=high
  (it is the LCP element).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROOT_R = ROOT.resolve()

IMG_RE = re.compile(r"<img\b[^>]*?/?>", re.S)
PICTURE_RE = re.compile(r"<picture>.*?</picture>", re.S | re.I)
SRC_RE = re.compile(r"<source\b[^>]*?/?>", re.S | re.I)
ATTR_RE = re.compile(r"([\w-]+)\s*=\s*\"([^\"]*)\"")


def resolve(base: Path, url: str) -> Path:
    """Resolve a site-relative or page-relative URL to an absolute path."""
    u = url.strip()
    if u.startswith("/"):
        return (ROOT_R / u.lstrip("/")).resolve()
    return (base / u).resolve()


def avif_exists(base: Path, url: str) -> bool:
    if not url.lower().endswith(".webp"):
        return False
    return resolve(base, url) .with_suffix(".avif").exists()


def attrs_of(tag: str) -> dict:
    return {m.group(1).lower(): m.group(2) for m in ATTR_RE.finditer(tag)}


CAND_RE = re.compile(r"^(.*?\.webp)(\s+.*)?$", re.I)


def srcset_to_avif(srcset: str, base: Path) -> str | None:
    out = []
    for part in srcset.split(","):
        part = part.strip()
        if not part:
            continue
        m = CAND_RE.match(part)
        if not m:
            continue
        url, desc = m.group(1), (m.group(2) or "")
        if avif_exists(base, url):
            out.append(url[:-5] + ".avif" + desc)
    return ", ".join(out) if out else None


def single_src_to_avif(src: str, base: Path) -> str | None:
    src = src.strip()
    if avif_exists(base, src):
        return src[:-5] + ".avif"
    return None


def make_source(avif_srcset: str, sizes: str | None) -> str:
    s = f'<source type="image/avif" srcset="{avif_srcset}"'
    if sizes:
        s += f' sizes="{sizes}"'
    return s + ">"


def transform_picture(block: str, base: Path) -> str:
    for m in SRC_RE.finditer(block):
        tag = m.group(0)
        a = attrs_of(tag)
        if a.get("type", "").lower() != "image/webp":
            continue
        srcset = a.get("srcset")
        if not srcset:
            continue
        av = srcset_to_avif(srcset, base)
        if av:
            ins = make_source(av, a.get("sizes"))
            return block[: m.start()] + ins + block[m.start():]
    return block


def add_attrs_to_img(tag: str, extra: str) -> str:
    """Insert attributes before the closing > of an <img> tag."""
    if tag.rstrip().endswith("/>"):
        return tag.rstrip()[:-2] + f" {extra}/>"
    return tag.rstrip()[:-1] + f" {extra}>"


def transform_img(tag: str, base: Path, force_eager: bool) -> str:
    a = attrs_of(tag)
    src = a.get("src", "")
    srcset = a.get("srcset")

    avif_srcset = srcset_to_avif(srcset, base) if srcset else (
        single_src_to_avif(src, base) if src else None)
    if not avif_srcset:
        return tag

    if force_eager:
        tag = tag.replace('loading="lazy"', 'loading="eager"', 1)
        if "fetchpriority" not in tag:
            tag = add_attrs_to_img(tag, 'fetchpriority="high"')

    source = make_source(avif_srcset, a.get("sizes"))
    return f"<picture>{source}{tag}</picture>"


def process_file(path: Path) -> None:
    html = path.read_text(encoding="utf-8")
    base = path.parent
    is_product_page = path.parent != ROOT

    pics = []
    def pic_sub(m):
        pics.append(transform_picture(m.group(0), base))
        return f"\x00PIC{len(pics)-1}\x00"
    html = PICTURE_RE.sub(pic_sub, html)

    first_gallery_done = [False]
    def img_sub(m):
        tag = m.group(0)
        a = attrs_of(tag)
        refs_webp = ".webp" in a.get("src", "") or ".webp" in a.get("srcset", "")
        if not refs_webp:
            return tag
        force = (is_product_page and not first_gallery_done[0]
                 and "/build/display/" in a.get("src", ""))
        if force:
            first_gallery_done[0] = True
        return transform_img(tag, base, force)
    html = IMG_RE.sub(img_sub, html)

    html = re.sub("\x00PIC(\\d+)\x00", lambda m: pics[int(m.group(1))], html)
    path.write_text(html, encoding="utf-8")
    print("processed", path.relative_to(ROOT))


def main():
    files = [ROOT / "index.html", ROOT / "about.html"]
    for d in sorted(ROOT.iterdir()):
        if d.is_dir() and (d / "index.html").exists():
            files.append(d / "index.html")
    for f in files:
        process_file(f)


if __name__ == "__main__":
    main()
