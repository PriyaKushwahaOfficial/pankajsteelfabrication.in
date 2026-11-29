"""Generate lossless .avif next to every .webp that pages actually load.
Pixel-identical quality; browsers pick AVIF via <picture>/<source>."""
import os
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent

TARGETS = []

# Homepage product cards + hero + features + misc top-level images
TARGETS += list((ROOT / "img" / "Products" / "homepage").glob("*.webp"))
TARGETS += list((ROOT / "img" / "hero").glob("*.webp"))
TARGETS += list((ROOT / "img" / "Features").glob("*.webp"))
TARGETS += list((ROOT / "img").glob("*.webp"))

# Subpage gallery display images only (thumbs/zoom load post-click or unused)
for d in (ROOT / "img" / "Products").iterdir():
    disp = d / "build" / "display"
    if disp.is_dir():
        TARGETS += list(disp.glob("*.webp"))

seen, done, skipped, failed = set(), 0, 0, []
t0 = time.time()
for p in TARGETS:
    if p in seen:
        continue
    seen.add(p)
    out = p.with_suffix(".avif")
    if out.exists():
        skipped += 1
        continue
    try:
        Image.open(p).save(out, "AVIF", lossless=True)
        done += 1
        if done % 25 == 0:
            print(f"{done} done, {skipped} skipped, {len(failed)} failed "
                  f"({time.time()-t0:.0f}s)", flush=True)
    except Exception as e:  # noqa: BLE001
        failed.append((str(p), str(e)))
        print("FAIL", p, e, flush=True)

print(f"DONE: {done} converted, {skipped} already existed, {len(failed)} failed")
