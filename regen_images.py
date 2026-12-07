"""
Regenerate ALL served product images CLEAN (no watermark) from the
original sources, reversing bake_watermark.py so a fresh, single,
darker watermark can be applied afterwards.

WHAT IT DOES
------------
For every img/Products/<product>/source/ folder:
  - sorts source files EXACTLY like the original pipeline
    (plain alphabetical sorted(), jpg/jpeg/png only)
  - VERIFIES the ordering first: regenerates display image #001 in
    memory and pixel-compares its top edge against the existing
    (watermarked) display-001.webp. The watermark never reaches the
    top rows, so a match proves filename order + resize params are
    identical. Mismatch -> product is SKIPPED and reported.
  - rewrites all build variants: display/thumbs/zoom-desktop/
    zoom-tablet/zoom-mobile/webp-original (.webp lossless)
    + display .avif (lossless)

For img/Products/homepage/input/*.png:
  - rewrites <product>-<260|520|800|1000>-lossless.{webp,avif}
    (width-resized, LANCZOS, lossless) and <product>-260.jpg (q92)

USAGE
-----
    python regen_images.py              # regenerate everything
    python regen_images.py --dry-run    # verify only, write nothing
    python regen_images.py steel-gates  # only products matching text

After this finishes, run:  python bake_watermark.py
(sources in */source/ and */input/ are NEVER modified)
"""

import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
IMG_PRODUCTS = ROOT / "img" / "Products"

VARIANTS = {
    "display": (900, 1200),
    "thumbs": (260, 350),
    "zoom-desktop": (1200, 1600),
    "zoom-tablet": (1024, 1365),
    "zoom-mobile": (900, 1200),
    "webp-original": None,
}
AVIF_VARIANTS = {"display"}
SOURCE_EXTS = (".jpg", ".jpeg", ".png")
HOMEPAGE_SIZES = [260, 520, 800, 1000]


def load_source(path: Path) -> Image.Image:
    """Same pipeline as the original process_product_images.py."""
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def verify_order(product_dir: Path, first_img: Image.Image) -> bool:
    """Pixel-compare top strip of regenerated #001 vs existing baked file."""
    existing = product_dir / "build" / "display" / f"{product_dir.name}-001.webp"
    if not existing.exists():
        return False
    ref = np.asarray(Image.open(existing).convert("RGB"))
    new = np.asarray(first_img.convert("RGB"))
    if ref.shape != new.shape:
        return False
    strip_h = max(2, int(ref.shape[0] * 0.03))
    return bool(np.array_equal(ref[:strip_h], new[:strip_h]))


def regen_product_image(task):
    """Worker: regenerate all variants for one source image."""
    product, index, src_str = task
    src = Path(src_str)
    base = f"{product}-{index:03d}"
    out = []
    try:
        img = load_source(src)
        for variant, max_size in VARIANTS.items():
            vdir = IMG_PRODUCTS / product / "build" / variant
            vdir.mkdir(parents=True, exist_ok=True)
            im = img.copy()
            if max_size:
                im.thumbnail(max_size, Image.Resampling.LANCZOS)
            im.save(vdir / f"{base}.webp", "WEBP", lossless=True)
            if variant in AVIF_VARIANTS:
                im.save(vdir / f"{base}.avif", "AVIF", lossless=True)
            out.append(str(vdir / f"{base}.webp"))
        return product, index, True, ""
    except Exception as e:
        return product, index, False, str(e)


def regen_homepage_image(task):
    """Worker: regenerate homepage card images for one input png."""
    src_str, = task
    src = Path(src_str)
    product = src.stem.lower()
    outdir = IMG_PRODUCTS / "homepage"
    try:
        img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
        w0, h0 = img.size
        for w in HOMEPAGE_SIZES:
            h = int(h0 * w / w0)
            im = img.resize((w, h), Image.Resampling.LANCZOS)
            im.save(outdir / f"{product}-{w}-lossless.webp", "WEBP", lossless=True)
            im.save(outdir / f"{product}-{w}-lossless.avif", "AVIF", lossless=True)
        small = img.resize((260, int(h0 * 260 / w0)), Image.Resampling.LANCZOS)
        small.save(outdir / f"{product}-260.jpg", "JPEG", quality=92, optimize=True)
        return product, True, ""
    except Exception as e:
        return product, False, str(e)


def collect_product_tasks(flt: str, dry_run: bool):
    tasks = []
    for product_dir in sorted(IMG_PRODUCTS.iterdir()):
        product = product_dir.name
        if product == "homepage" or not product_dir.is_dir():
            continue
        if flt and flt not in product:
            continue
        src_dir = product_dir / "source"
        if not src_dir.is_dir():
            continue
        files = sorted(f for f in src_dir.iterdir()
                       if f.is_file() and f.suffix.lower() in SOURCE_EXTS)
        if not files:
            continue

        # --- ordering verification (serial, one image) ---
        probe = load_source(files[0])
        probe.thumbnail(VARIANTS["display"], Image.Resampling.LANCZOS)
        if not verify_order(product_dir, probe):
            print(f"  !! {product}: ORDER/PARAMS MISMATCH - SKIPPED "
                  f"(sources={len(files)})")
            continue
        print(f"  {product}: verified ({len(files)} images)")

        for i, f in enumerate(files, start=1):
            tasks.append((product, i, str(f)))
    return tasks


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry_run = "--dry-run" in sys.argv
    workers = 4
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])
    flt = args[0].lower() if args else ""

    product_tasks = collect_product_tasks(flt, dry_run)

    hp_dir = IMG_PRODUCTS / "homepage" / "input"
    hp_tasks = []
    if hp_dir.is_dir() and (not flt or "homepage" in flt):
        inputs = sorted(f for f in hp_dir.iterdir()
                        if f.is_file() and f.suffix.lower() in
                        (".png", ".jpg", ".jpeg", ".webp"))
        hp_tasks = [(str(f),) for f in inputs]
        print(f"homepage: {len(hp_tasks)} inputs")

    total = len(product_tasks) + len(hp_tasks)
    print(f"\nTotal source images to regenerate: {total}\n")
    if dry_run or total == 0:
        return

    done = errors = 0
    with Pool(processes=workers) as pool:
        for product, index, ok, err in pool.imap_unordered(
                regen_product_image, product_tasks, chunksize=2):
            done += 1
            if not ok:
                errors += 1
                print(f"  ERROR {product}-{index:03d}: {err}")
            if done % 50 == 0:
                print(f"  progress: {done}/{len(product_tasks)} product images")

        hp_done = hp_err = 0
        for product, ok, err in pool.imap_unordered(
                regen_homepage_image, hp_tasks):
            hp_done += 1
            if not ok:
                hp_err += 1
                print(f"  ERROR homepage/{product}: {err}")

    print(f"\nFinished. product_images={done - errors}/{done} "
          f"homepage={hp_done - hp_err}/{hp_done} errors={errors + hp_err}")


if __name__ == "__main__":
    main()
