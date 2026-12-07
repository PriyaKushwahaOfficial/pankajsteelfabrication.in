"""
Burn the "Pankaj Steel Fabrication / 9810776115" watermark INTO the
product image files, so it survives right-click -> "Save image as".

WHAT IT PROCESSES
-----------------
- img/Products/<product>/build/{display,thumbs,zoom-desktop,
  zoom-tablet,zoom-mobile,webp-original}/*.webp|avif
- img/Products/homepage/*.{webp,avif,jpg,jpeg}

Watermark spec matches the previous CSS overlay:
  - centered, rotated -18 degrees (counter-clockwise)
  - line 1: "Pankaj Steel Fabrication" (bold)
  - line 2: "9810776115"
  - dual-tone: dark offset copy + white copy (visible on light/dark)
  - width ~90% of image for gallery/homepage sizes,
    ~55% for zoom variants (matches what was shown on screen)

USAGE
-----
    python bake_watermark.py              # process everything (4 workers)
    python bake_watermark.py --dry-run    # list files, change nothing
    python bake_watermark.py zoom-desktop # only paths containing this text
    python bake_watermark.py --workers 2  # limit parallelism

Re-runnable: each folder gets a .watermarked.txt marker; already
processed files are skipped. Delete a marker file to re-do a folder.
Sources in */source/ are NEVER touched.
"""

import sys
from multiprocessing import Pool
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
IMG_PRODUCTS = ROOT / "img" / "Products"

BUILD_VARIANTS = [
    "display", "thumbs", "zoom-desktop",
    "zoom-tablet", "zoom-mobile", "webp-original",
]

IMG_EXTS = {".webp", ".avif", ".jpg", ".jpeg"}

# Watermark width as a fraction of image width, per folder kind
RATIO_DISPLAY = 0.90      # gallery grid + homepage cards
RATIO_ZOOM = 0.68         # lightbox images

NAME_TEXT = "Pankaj Steel Fabrication"
PHONE_TEXT = "9810776115"

# Rotation: CSS rotate(-18deg) == 18 deg counter-clockwise == PIL rotate(18)
ROTATE_DEG = 18

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def get_font(size: int):
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def fit_font(draw, text, target_w, start_size):
    """Largest font size <= start_size that fits target_w."""
    size = start_size
    while size > 8:
        font = get_font(size)
        w = draw.textlength(text, font=font)
        if w <= target_w:
            return font, w
        size = int(size * 0.94)
    font = get_font(8)
    return font, draw.textlength(text, font=font)


def watermark_tile(wm_w: int):
    """Small RGBA tile with the rotated watermark, sized to its content."""
    # Tile covers the text block plus rotation margin
    tile_w = int(wm_w * 1.30)
    tile_h = int(wm_w * 0.34)
    tile = Image.new("RGBA", (tile_w, tile_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)

    # SVG was 400x96: name 24px, phone 20px -> scale by wm_w/400
    s_name = max(10, int(wm_w * 24 / 400))
    s_phone = max(9, int(wm_w * 20 / 400))

    max_text_w = wm_w * 0.94
    font_name, w_name = fit_font(draw, NAME_TEXT, max_text_w, s_name)
    font_phone, w_phone = fit_font(draw, PHONE_TEXT, max_text_w, s_phone)

    h_name = s_name * 1.30
    h_phone = s_phone * 1.30
    gap = s_name * 0.35
    block_h = h_name + gap + h_phone

    cx, cy = tile_w / 2, tile_h / 2
    top = cy - block_h / 2

    offset = max(2, int(wm_w * 0.006))  # dark-copy offset (emboss)

    def draw_line(y, text, font, w):
        x = cx - w / 2
        # Dual-tone: dark copy offset down-right, white copy on top.
        # Strong single-pass values (darker, clearly visible).
        draw.text((x + offset, y + offset), text, font=font,
                  fill=(0, 0, 0, 205))
        draw.text((x, y), text, font=font,
                  fill=(255, 255, 255, 245))

    draw_line(top, NAME_TEXT, font_name, w_name)
    draw_line(top + h_name + gap, PHONE_TEXT, font_phone, w_phone)

    return tile.rotate(ROTATE_DEG, resample=Image.Resampling.BICUBIC,
                       expand=True, fillcolor=(0, 0, 0, 0))


def bake_file(path_str: str, ratio: float):
    """Worker: bake one file. Returns (path_str, ok, error)."""
    path = Path(path_str)
    try:
        img = Image.open(path)
        img = ImageOps.exif_transpose(img)
        base = img.convert("RGBA")

        wm_w = max(40, int(base.width * ratio))
        tile = watermark_tile(wm_w)

        layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        px = (base.width - tile.width) // 2
        py = (base.height - tile.height) // 2
        layer.paste(tile, (px, py), tile)
        base.alpha_composite(layer)

        ext = path.suffix.lower()
        if ext == ".webp":
            base.save(path, "WEBP", lossless=True)
        elif ext == ".avif":
            base.save(path, "AVIF", lossless=True)
        elif ext in (".jpg", ".jpeg"):
            base.convert("RGB").save(path, "JPEG", quality=92, optimize=True)
        else:
            return path_str, False, "unsupported ext"
        return path_str, True, ""
    except Exception as e:
        return path_str, False, str(e)


def iter_targets():
    """Yield (directory, ratio, label) for every folder with product images."""
    for product_dir in sorted(IMG_PRODUCTS.iterdir()):
        if not product_dir.is_dir():
            continue
        build = product_dir / "build"
        if build.is_dir():
            for variant in BUILD_VARIANTS:
                vdir = build / variant
                if vdir.is_dir():
                    ratio = RATIO_ZOOM if variant.startswith("zoom") else RATIO_DISPLAY
                    yield vdir, ratio, f"{product_dir.name}/{variant}"
    homepage = IMG_PRODUCTS / "homepage"
    if homepage.is_dir():
        yield homepage, RATIO_DISPLAY, "homepage"


def marker_path(directory: Path) -> Path:
    return directory / ".watermarked.txt"


def already_done(directory: Path) -> set:
    marker = marker_path(directory)
    if marker.exists():
        return set(marker.read_text().split())
    return set()


def mark_done(directory: Path, name: str):
    with marker_path(directory).open("a", encoding="utf-8") as f:
        f.write(name + "\n")


def _job(task):
    return bake_file(task[0], task[1])


def collect_tasks(flt: str):
    """Return list of (path_str, ratio, directory, label)."""
    tasks = []
    for directory, ratio, label in iter_targets():
        if flt and flt not in label.lower():
            continue
        files = [p for p in sorted(directory.iterdir())
                 if p.is_file() and p.suffix.lower() in IMG_EXTS]
        if not files:
            continue
        finished = already_done(directory)
        todo = [p for p in files if p.name not in finished]
        if todo:
            print(f"{label}: {len(todo)} to process "
                  f"({len(files) - len(todo)} already done)")
            for p in todo:
                tasks.append((str(p), ratio, directory, label))
    return tasks


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry_run = "--dry-run" in sys.argv
    workers = 4
    if "--workers" in sys.argv:
        i = sys.argv.index("--workers")
        workers = int(sys.argv[i + 1])
    flt = args[0].lower() if args else ""

    tasks = collect_tasks(flt)
    total = len(tasks)
    print(f"\nTotal files to bake: {total}\n")
    if dry_run or total == 0:
        if dry_run:
            for t, *_ in tasks[:50]:
                print("  would bake:", t)
            if total > 50:
                print(f"  ... and {total - 50} more")
        return

    done = errors = 0
    with Pool(processes=workers) as pool:
        for path_str, ok, err in pool.imap_unordered(_job, tasks, chunksize=4):
            if ok:
                done += 1
                # find directory for marker
                p = Path(path_str)
                mark_done(p.parent, p.name)
            else:
                errors += 1
                print(f"  ERROR {path_str}: {err}")
            if (done + errors) % 200 == 0:
                print(f"  progress: {done + errors}/{total} "
                      f"(baked={done}, errors={errors})")

    print(f"\nFinished. baked={done} errors={errors}")


if __name__ == "__main__":
    main()
