"""
Add new images to the Aluminium Work subpage gallery.

HOW TO USE
----------
1. Put your new images (jpg, jpeg, png, webp, avif, bmp, tiff, gif ...)
   into:  img/Products/aluminium-work/source-new/
   (create the folder if it doesn't exist)

   OR pass any folder as an argument:
       python add_aluminium_images.py "D:\\path\\to\\images"

2. Run:
       python add_aluminium_images.py

WHAT IT DOES
------------
- Converts each image into the same variants used across the site:
      display (900x1200)   -> .webp + .avif
      thumbs  (260x350)    -> .webp
      zoom-desktop (1200x1600) -> .webp
      zoom-tablet  (1024x1365) -> .webp
      zoom-mobile  (900x1200)  -> .webp
      webp-original        -> .webp
- Continues numbering after the highest existing aluminium-work-NNN
- Appends matching <div class="img-card"> blocks inside
  .product-gallery in aluminium-work/index.html

NOTE: Images already in img/Products/aluminium-work/source/ are NOT
re-processed — only files inside source-new/ (or the folder you pass)
are added.
"""

import os
import re
import sys
from pathlib import Path

from PIL import Image, ImageOps

# ------------------------------------------------------------------
# Paths
# ------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
PRODUCT = "aluminium-work"
IMG_DIR = ROOT / "img" / "Products" / PRODUCT
SOURCE_DEFAULT = IMG_DIR / "source-new"
BUILD_DIR = IMG_DIR / "build"
PAGE_FILE = ROOT / PRODUCT / "index.html"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".bmp", ".tif", ".tiff", ".gif"}

# Same target sizes as process_product_images.py
VARIANTS = {
    "display": (900, 1200),
    "thumbs": (260, 350),
    "zoom-desktop": (1200, 1600),
    "zoom-tablet": (1024, 1365),
    "zoom-mobile": (900, 1200),
    "webp-original": None,
}
AVIF_VARIANTS = {"display"}   # only display gets .avif (matches existing files)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------
def natural_key(path: Path):
    """Sort 'img2.jpg' after 'img10.jpg' style names."""
    return [int(t) if t.isdigit() else t.lower()
            for t in re.split(r"(\d+)", path.name)]


def collect_sources(folder: Path):
    files = [p for p in folder.iterdir()
             if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
    return sorted(files, key=natural_key)


def next_index() -> int:
    """Find the highest existing aluminium-work-NNN number in display/."""
    highest = 0
    display = BUILD_DIR / "display"
    if display.is_dir():
        for f in display.iterdir():
            m = re.match(rf"{PRODUCT}-(\d+)\.", f.name, re.IGNORECASE)
            if m:
                highest = max(highest, int(m.group(1)))
    return highest + 1


def load_rgb(path: Path) -> Image.Image:
    """Open any format, fix EXIF rotation, flatten transparency to white."""
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)

    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        img = img.convert("RGBA")
        background = Image.new("RGBA", img.size, (255, 255, 255, 255))
        background.alpha_composite(img)
        img = background.convert("RGB")
    else:
        img = img.convert("RGB")

    return img


def convert_one(src: Path, index: int):
    """Convert one source image into all build variants."""
    base = f"{PRODUCT}-{index:03d}"
    img = load_rgb(src)

    for variant, max_size in VARIANTS.items():
        out_dir = BUILD_DIR / variant
        out_dir.mkdir(parents=True, exist_ok=True)

        img_copy = img.copy()
        if max_size:
            img_copy.thumbnail(max_size, Image.Resampling.LANCZOS)

        img_copy.save(out_dir / f"{base}.webp", "WEBP", lossless=True)

        if variant in AVIF_VARIANTS:
            img_copy.save(out_dir / f"{base}.avif", "AVIF")

    return base


def gallery_card(base: str, loading: str = "lazy", eager: bool = False) -> str:
    """Build one .img-card line matching aluminium-work/index.html markup."""
    fetch = ' fetchpriority="high"' if eager else ""
    return (
        f'    <div class="img-card"><picture>'
        f'<source type="image/avif" srcset="../img/Products/{PRODUCT}/build/display/{base}.avif">'
        f'<img src="../img/Products/{PRODUCT}/build/display/{base}.webp" '
        f'alt="Aluminium Work design {base[-3:]}" loading="{loading}" '
        f'data-zoom-desktop="../img/Products/{PRODUCT}/build/zoom-desktop/{base}.webp" '
        f'data-zoom-tablet="../img/Products/{PRODUCT}/build/zoom-tablet/{base}.webp" '
        f'data-zoom-mobile="../img/Products/{PRODUCT}/build/zoom-mobile/{base}.webp"{fetch}>'
        f'</picture></div>'
    )


def insert_into_page(cards: list[str]):
    """Append card lines right after the last .img-card inside .product-gallery."""
    html = PAGE_FILE.read_text(encoding="utf-8")

    gallery_pos = html.find('<div class="product-gallery">')
    if gallery_pos == -1:
        raise SystemExit("Could not find .product-gallery in " + str(PAGE_FILE))

    # Each card is a single line containing class="img-card"; insert after the last one.
    last_card = html.rfind('class="img-card"', 0, html.find("</section>", gallery_pos))
    if last_card == -1:
        raise SystemExit("No .img-card found inside gallery — aborting.")

    line_end = html.find("\n", last_card)
    block = "\n".join(cards) + "\n"
    html = html[:line_end + 1] + block + html[line_end + 1:]

    PAGE_FILE.write_text(html, encoding="utf-8")


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------
def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE_DEFAULT
    folder = folder if folder.is_absolute() else (ROOT / folder)

    if not folder.is_dir():
        raise SystemExit(f"Folder not found: {folder}\n"
                         f"Create it and put your new images inside, "
                         f"or pass a folder path as an argument.")

    sources = collect_sources(folder)
    if not sources:
        raise SystemExit(f"No supported images found in {folder}")

    start = next_index()
    print(f"Found {len(sources)} image(s) in {folder}")
    print(f"Numbering will start at {PRODUCT}-{start:03d}\n")

    cards = []
    for i, src in enumerate(sources):
        index = start + i
        base = convert_one(src, index)
        print(f"  {src.name}  ->  {base}.webp / .avif (display)")
        cards.append(gallery_card(base))

    insert_into_page(cards)
    print(f"\nDone. Added {len(cards)} image(s) to {PAGE_FILE}")
    print("Open aluminium-work/index.html in a browser to verify.")


if __name__ == "__main__":
    main()
