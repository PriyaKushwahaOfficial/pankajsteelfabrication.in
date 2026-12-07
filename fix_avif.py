"""Re-encode every .avif under img/ from its sibling .webp at AVIF quality=96.

The sibling .webp is the lossless master (already watermarked where applicable),
so decoding it and re-encoding as AVIF q96 gives the best quality AVIF can do
(~40.8dB) while keeping files small for PageSpeed.
"""
import sys, os
from pathlib import Path
from multiprocessing import Pool
from PIL import Image

ROOT = Path(__file__).parent
IMG_DIR = ROOT / "img"
QUALITY = 96


def find_pairs():
    pairs = []
    for avif in IMG_DIR.rglob("*.avif"):
        webp = avif.with_suffix(".webp")
        if webp.exists():
            pairs.append((webp, avif))
        else:
            print("NO WEBP SIBLING:", avif)
    return pairs


def work(pair):
    webp, avif = pair
    try:
        im = Image.open(webp)
        im.load()
        if im.mode != "RGB":
            im = im.convert("RGB")
        tmp = avif.with_suffix(".avif.tmp")
        im.save(tmp, "AVIF", quality=QUALITY)
        os.replace(tmp, avif)
        return (str(avif), None)
    except Exception as e:
        return (str(avif), repr(e))


def main():
    pairs = find_pairs()
    print(f"{len(pairs)} avif files to re-encode at q{QUALITY}")
    done = err = 0
    with Pool(4) as pool:
        for i, (path, error) in enumerate(pool.imap_unordered(work, pairs), 1):
            if error:
                err += 1
                print("ERR", path, error)
            else:
                done += 1
            if i % 50 == 0:
                print(f"  progress: {i}/{len(pairs)}")
    print(f"Finished. done={done} errors={err}")


if __name__ == "__main__":
    main()
