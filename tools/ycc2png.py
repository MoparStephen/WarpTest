"""Convert a SpeedTest frame dump (32-bit Y Cr Cb A, big-endian bytes) to an RGB PNG.

usage: python ycc2png.py <dump.raw> <width> <height> [out.png] [--card card.json]

With --card, also measure each patch of the colour test card (tools/mktestcard.py) in
the dump and print its RGB against the expected value.
"""
import json
import sys

from PIL import Image


def ycc_to_rgb(y, cr, cb):
    # Studio-range BT.601, the inverse of what rgb2ycrcb does
    yy = (y - 16) * 255.0 / 219.0
    crr = (cr - 128) * 255.0 / 224.0
    cbb = (cb - 128) * 255.0 / 224.0
    r = yy + 1.402 * crr
    g = yy - 0.344136 * cbb - 0.714136 * crr
    b = yy + 1.772 * cbb
    return tuple(max(0, min(255, int(round(v)))) for v in (r, g, b))


def load(path, w, h):
    d = open(path, "rb").read()
    if len(d) < w * h * 4:
        sys.exit(f"{path}: {len(d)} bytes, expected {w * h * 4}")
    img = Image.new("RGB", (w, h))
    px = img.load()
    for i in range(w * h):
        y, cr, cb = d[i * 4], d[i * 4 + 1], d[i * 4 + 2]
        px[i % w, i // w] = ycc_to_rgb(y, cr, cb)
    return img


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    card = None
    if "--card" in sys.argv:
        card = sys.argv[sys.argv.index("--card") + 1]
        args.remove(card)
    if len(args) < 3:
        sys.exit(__doc__)
    src, w, h = args[0], int(args[1]), int(args[2])
    out = args[3] if len(args) > 3 else src.rsplit(".", 1)[0] + ".png"
    img = load(src, w, h)
    img.save(out)
    print("wrote", out)
    if card:
        px = img.load()
        worst = 0
        for p in json.load(open(card)):
            x0, y0, x1, y1 = p["rect"]
            # Average the middle half of the patch, away from the edges
            xs = range(x0 + (x1 - x0) // 4, x1 - (x1 - x0) // 4)
            ys = range(y0 + (y1 - y0) // 4, y1 - (y1 - y0) // 4)
            n = len(xs) * len(ys)
            got = [sum(px[x, y][c] for x in xs for y in ys) / n for c in range(3)]
            err = max(abs(g - e) for g, e in zip(got, p["rgb"]))
            worst = max(worst, err)
            print(f"{p['name']:>10}  want {tuple(p['rgb'])}  got ({got[0]:.0f}, {got[1]:.0f}, {got[2]:.0f})  err {err:.1f}")
        print(f"worst error {worst:.1f}")


if __name__ == "__main__":
    main()
