"""Bit-exact model of the warps in Jeff Minter's warp1.a to warp7.a (WarpTest tutorial/).

usage:
  python warp_model.py --warp 1..7 --ctr N [--out frame.png] [--raw frame.raw]
  python warp_model.py --warp 7 --match dump.raw     (find the ctr that drew a frame dump)

As a module: params(warp, ctr), source_tile(warp), coords(p), render(p, tile), to_rgb(...).

What the MPE code does, in integer arithmetic (see docs/warp_deep_dive.md):
  per scanline j:  start (X, Y) in 16.16; step-per-pixel (XI, YI) in 8:24
  per pixel k:     u = X + sum(xi_m, m<k), xi_m = (XI >> 8) + m * xii    (same for v)
  after each line: X += XS >> 8, XS += XSS, XSS += XSSS, XI += XIS      (same for Y)
  sample:          bilinear blend of the 4 tile pixels around (u, v), tile wrapped by mask,
                   with the weights = top 14 fraction bits of u and v, as mul_p ru/rv uses them
"""
import argparse
import os
import sys

import numpy as np

W, H = 360, 240
HERE = os.path.dirname(os.path.abspath(__file__))
TUTORIAL = os.path.join(os.path.dirname(HERE), "tutorial")
MASK32 = 0xFFFFFFFF


# --------------------------------------------------------------------------- parameters

def triangle(ctr):
    """warp7: bits #10,>>#0 ; sub #$3ff ; abs ; sub #$1ff  ->  -511 .. 513, period 2048"""
    t = ctr & 0x7FF
    return abs(t - 0x3FF) - 0x1FF


AFFINE = dict(xii=0, yii=0, xss=0, yss=0, xis=0, yis=0, xsss=0, ysss=0, tile=8)


def params(warp, ctr):
    """The registers drawframe sets up, for frame counter ctr (before ctr += 1).

    Warps 1-5 step in 16.16 with no higher terms; their xi/yi/xs/ys are kept here
    in the 8:24 form warps 6-7 use (<< 8, exact), so one coords() serves all seven.
    Warp 1 scrolls by the field counter: pass that as ctr.
    """
    if warp == 1:
        p = dict(AFFINE, x=ctr << 16, y=ctr << 16,
                 xi=0x10000 << 8, yi=0, xs=0, ys=0x10000 << 8)
    elif warp in (2, 3, 4, 5):
        p = dict(AFFINE, x=ctr << 13, y=ctr << 14,
                 xi=0x2000 << 8, yi=0x400 << 8, xs=0xC00 << 8, ys=0x1400 << 8)
        # warp5's pipelined loop pre-increments x and never takes it back (warp6 adds
        # "sub xi,x" after the loop), so each 64-pixel DMA chunk starts one xi late in u.
        p["chunk_skip"] = warp == 5
    elif warp == 6:
        p = dict(x=ctr << 13, y=ctr << 14,
                 xi=0x300000, yi=0x180000, xii=-0x40, yii=-0x10,
                 xs=0xC0000, ys=0x140000,
                 xss=-0x1000, yss=-0x1C00, xis=-0x300, yis=-0x40,
                 xsss=0x40, ysss=0x22, tile=8)
    elif warp == 7:
        t = triangle(ctr)
        p = dict(x=ctr << 15, y=ctr << 14,
                 xi=(t * 30) << 9, yi=(t * 20) << 8,       # mul #30,xi,>>#-9,xi etc.
                 xs=(t * 15) << 8, ys=(t * 23) << 9,
                 xii=-0x20, yii=-0x60,
                 xss=-0x1000, yss=-0x1C00, xis=-0x300, yis=-0x2C0,
                 xsss=0x40, ysss=0x22, tile=16)
    else:
        raise ValueError("warp must be 1 to 7")
    p["warp"], p["ctr"] = warp, ctr
    return p


# --------------------------------------------------------------------------- source tiles

def lfsr_tile(noise=True):
    """warps 2-6: 64 pixels from the Graphics Gems 1 shift-register generator, then a red cross.
    warp 1: black ($10808000) under the same cross."""
    mask, r = 0xA3000000, 0xB3725309
    px = []
    for _ in range(64):
        bit = r & 1
        r >>= 1
        if bit:
            r ^= mask
        px.append(r if noise else 0x10808000)
    for i in range(8):
        px[32 + i] = 0x51F05A00          # row 4
        px[4 + 8 * i] = 0x51F05A00       # column 4
    return np.array(px, dtype=np.uint32).reshape(8, 8)


def llama_tile():
    vals = []
    for line in open(os.path.join(TUTORIAL, "llama.hex")):
        line = line.strip()
        if line.startswith(".dc.l"):
            vals.append(int(line.split()[1], 16))
    return np.array(vals[:256], dtype=np.uint32).reshape(16, 16)


def source_tile(warp):
    return llama_tile() if warp == 7 else lfsr_tile(noise=warp != 1)


def nearest_warp(warp):
    """Warps 1 and 2 fetch one pixel (ld_p (xy) at the integer position); 3-7 blend four."""
    return warp in (1, 2)


def tile_vectors(tile):
    """ld_p of a 32-bit pixel with CH-NORM: 2.14 small vector (Y, Cr-128, Cb-128) << 6."""
    t = tile.astype(np.int64)
    y = (t >> 24) & 0xFF
    cr = ((t >> 16) & 0xFF) - 128
    cb = ((t >> 8) & 0xFF) - 128
    return np.stack([y, cr, cb], axis=-1) << 6


# --------------------------------------------------------------------------- coordinates

def coords(p, order=3):
    """u, v (16.16, int64, unwrapped) for every screen pixel.

    order limits the terms, for the step-by-step pictures:
      0: affine only (xi/yi per pixel, xs/ys per line)
      1: + xii/yii (per-pixel change of the increment)
      2: + xss/yss and xis/yis (per-line change of step and increment)
      3: + xsss/ysss (per-line change of xss/yss): the full warp
    """
    k = np.arange(W, dtype=np.int64)
    tri = k * (k - 1) // 2
    ku = k + k // 64 if p.get("chunk_skip") else k     # warp5: u runs one step ahead per chunk
    xii = p["xii"] if order >= 1 else 0
    yii = p["yii"] if order >= 1 else 0
    xss = p["xss"] if order >= 2 else 0
    yss = p["yss"] if order >= 2 else 0
    xis = p["xis"] if order >= 2 else 0
    yis = p["yis"] if order >= 2 else 0
    xsss = p["xsss"] if order >= 3 else 0
    ysss = p["ysss"] if order >= 3 else 0
    x, y = p["x"], p["y"]
    xi, yi, xs, ys = p["xi"], p["yi"], p["xs"], p["ys"]
    U = np.empty((H, W), dtype=np.int64)
    V = np.empty((H, W), dtype=np.int64)
    for j in range(H):
        xi0, yi0 = xi >> 8, yi >> 8              # asr #8: 8:24 -> 16:16
        U[j] = x + ku * xi0 + xii * tri
        V[j] = y + k * yi0 + yii * tri
        x += xs >> 8                             # asr #8,xs,r0 ; add r0,x
        y += ys >> 8
        xs += xss
        ys += yss
        xi += xis
        yi += yis
        xss += xsss                              # in jmp's delay slots, after xs += xss
        yss += ysss
    return U, V


# --------------------------------------------------------------------------- rendering

def _mul(a, f):
    """mul_p ru/rv,Vj,>>#14 (rev 19): 2.14 x 2.14, top 16 bits of the 2.30 result."""
    return (a * f[..., None]) >> 14


def render(p, tile, U=None, V=None, nearest=False):
    """Returns the 360x240 frame as uint32 pixels (Y Cr Cb 00)."""
    if U is None:
        U, V = coords(p)
    n = tile.shape[0]
    m = n - 1
    vec = tile_vectors(tile)
    iu = (U >> 16) & m
    iv = (V >> 16) & m
    A = vec[iv, iu]
    if nearest:
        out = A
    else:
        B = vec[iv, (iu + 1) & m]
        C = vec[(iv + 1) & m, iu]
        D = vec[(iv + 1) & m, (iu + 1) & m]
        fu = (U >> 2) & 0x3FFF                   # the 14 MSBs of the fraction, as 2.14
        fv = (V >> 2) & 0x3FFF
        p2 = _mul(B - A, fu)                     # mul_p ru,pixel2  (b-a)*fu
        p4 = _mul(D - C, fu)                     # mul_p ru,pixel4  (d-c)*fu
        t = (A - C) + p2                         # sub_sv pixel3,pixel ; add_sv pixel2,pixel
        p4 = _mul(p4 - t, fv)                    # sub_sv pixel,pixel4 ; mul_p rv,pixel4
        out = A + p2 + p4                        # add_sv pixel2,pixel5 ; add_sv pixel4,pixel5
    # st_p: saturate 2.14 to Y 0..255, chroma -128..127, then CH-NORM adds 128 back
    y = np.clip(out[..., 0] >> 6, 0, 255)
    cr = np.clip(out[..., 1] >> 6, -128, 127) + 128
    cb = np.clip(out[..., 2] >> 6, -128, 127) + 128
    return ((y << 24) | (cr << 16) | (cb << 8)).astype(np.uint32)


def to_rgb(frame):
    """32-bit Y Cr Cb pixels to an RGB uint8 array (studio-range BT.601, as tools/ycc2png.py)."""
    f = frame.astype(np.int64)
    y = (((f >> 24) & 0xFF) - 16) * 255.0 / 219.0
    cr = (((f >> 16) & 0xFF) - 128) * 255.0 / 224.0
    cb = (((f >> 8) & 0xFF) - 128) * 255.0 / 224.0
    rgb = np.stack([y + 1.402 * cr, y - 0.344136 * cb - 0.714136 * cr, y + 1.772 * cb], axis=-1)
    return np.clip(np.rint(rgb), 0, 255).astype(np.uint8)


def load_raw(path):
    d = np.fromfile(path, dtype=">u4")
    return d[:W * H].reshape(H, W).astype(np.uint32)


def compare(frame, dump, skip_panel=True):
    """Count differing pixels (top 24 bits), outside the WarpTest panel (x 20-340, y 14-66)."""
    a = frame >> 8
    b = dump >> 8
    keep = np.ones((H, W), dtype=bool)
    if skip_panel:
        keep[14:66, 20:340] = False
    diff = (a != b) & keep
    return int(diff.sum()), int(keep.sum()), diff


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--warp", type=int, required=True, choices=range(1, 8))
    ap.add_argument("--ctr", type=int, default=0)
    ap.add_argument("--out")
    ap.add_argument("--raw")
    ap.add_argument("--match", help="frame dump: search ctr 0..--range for the best match")
    ap.add_argument("--range", type=int, default=2048)
    a = ap.parse_args()
    tile = source_tile(a.warp)
    if a.match:
        dump = load_raw(a.match)
        best = None
        for c in range(a.range):
            n, total, _ = compare(render(params(a.warp, c), tile, nearest=nearest_warp(a.warp)), dump)
            if best is None or n < best[1]:
                best = (c, n)
            if n == 0:
                break
        print(f"best ctr {best[0]}: {best[1]} of {total} pixels differ")
        return
    frame = render(params(a.warp, a.ctr), tile, nearest=nearest_warp(a.warp))
    if a.raw:
        frame.astype(">u4").tofile(a.raw)
    if a.out:
        from PIL import Image
        Image.fromarray(to_rgb(frame)).save(a.out)
        print("wrote", a.out)


if __name__ == "__main__":
    sys.exit(main())
