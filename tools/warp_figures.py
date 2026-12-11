"""Make the figures for docs/warp_deep_dive.md from the bit-exact model (warp_model.py).

usage: python warp_figures.py [outdir]      (default: ../docs/warps)
Needs numpy and Pillow only.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import warp_model as wm

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "docs", "warps")
os.makedirs(OUT, exist_ok=True)

BG = (255, 255, 255)
INK = (40, 40, 40)
GRID = (225, 225, 225)
U_COL = (230, 60, 50)       # u lines (source columns)
V_COL = (40, 150, 230)      # v lines (source rows)
SERIES = [(31, 119, 180), (255, 127, 14), (44, 160, 44), (214, 39, 40),
          (148, 103, 189), (140, 86, 75)]


def font(size):
    for f in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


F_TITLE, F_LABEL, F_SMALL = font(18), font(14), font(12)


def save(img, name):
    path = os.path.join(OUT, name)
    img.save(path, optimize=True)
    print("wrote", path)


def frame_img(frame, scale=1):
    img = Image.fromarray(wm.to_rgb(frame))
    if scale != 1:
        img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    return img


def tile_img(tile, cell=24, grid=True):
    n = tile.shape[0]
    img = Image.fromarray(wm.to_rgb(tile)).resize((n * cell, n * cell), Image.NEAREST)
    if grid:
        d = ImageDraw.Draw(img)
        for i in range(n + 1):
            d.line([(i * cell, 0), (i * cell, n * cell)], fill=(0, 0, 0), width=1)
            d.line([(0, i * cell), (n * cell, i * cell)], fill=(0, 0, 0), width=1)
    return img


def labelled(images, labels, cols, title=None, pad=10, label_h=24):
    """Grid of equally sized images with a caption under each."""
    w, h = images[0].size
    rows = (len(images) + cols - 1) // cols
    top = 34 if title else 0
    sheet = Image.new("RGB", (cols * (w + pad) + pad, top + rows * (h + label_h + pad) + pad), BG)
    d = ImageDraw.Draw(sheet)
    if title:
        d.text((pad, 8), title, font=F_TITLE, fill=INK)
    for i, (im, lab) in enumerate(zip(images, labels)):
        x = pad + (i % cols) * (w + pad)
        y = top + pad + (i // cols) * (h + label_h + pad)
        sheet.paste(im, (x, y))
        d.text((x, y + h + 3), lab, font=F_LABEL, fill=INK)
    return sheet


def isolines(frame, U, V, tile_n, dim=0.45, scale=2, step=1):
    """The frame, dimmed, with the source pixel grid drawn on it: red where the integer
    part of u changes, blue where v changes; thick where a whole tile boundary is crossed."""
    rgb = wm.to_rgb(frame).astype(np.float32) * dim + 255 * (1 - dim)
    # supersample the coordinates so the lines are 1 output pixel thick at scale
    H, W = U.shape
    big = np.repeat(np.repeat(rgb, scale, 0), scale, 1)
    # u and v at sub-pixel positions: linear interpolation between pixel centres is exact
    # enough for drawing (the mapping is smooth)
    Uf = U.astype(np.float64) / 65536.0
    Vf = V.astype(np.float64) / 65536.0
    yy = (np.arange(H * scale) + 0.5) / scale - 0.5
    xx = (np.arange(W * scale) + 0.5) / scale - 0.5

    def resample(F):
        x0 = np.clip(np.floor(xx).astype(int), 0, W - 2)
        y0 = np.clip(np.floor(yy).astype(int), 0, H - 2)
        fx = (xx - x0)[None, :]
        fy = (yy - y0)[:, None]
        a = F[y0][:, x0]
        b = F[y0][:, x0 + 1]
        c = F[y0 + 1][:, x0]
        d = F[y0 + 1][:, x0 + 1]
        return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy

    for F, col in ((resample(Uf), U_COL), (resample(Vf), V_COL)):
        cell = np.floor(F / step)
        edge = np.zeros(cell.shape, dtype=bool)
        edge[:, 1:] |= cell[:, 1:] != cell[:, :-1]
        edge[1:, :] |= cell[1:, :] != cell[:-1, :]
        tcell = np.floor(F / tile_n)
        tedge = np.zeros(cell.shape, dtype=bool)
        tedge[:, 1:] |= tcell[:, 1:] != tcell[:, :-1]
        tedge[1:, :] |= tcell[1:, :] != tcell[:-1, :]
        tedge |= np.roll(tedge, 1, 1) | np.roll(tedge, 1, 0)
        big[edge] = big[edge] * 0.35 + np.array(col) * 0.65
        big[tedge] = col
    return Image.fromarray(np.clip(big, 0, 255).astype(np.uint8))


def chart(series, xs, title, xlabel, ylabel, size=(760, 360), hline0=True, legend_pos="right",
          marks=None):
    """A small line chart. series: list of (label, values)."""
    w, h = size
    L, R, T, B = 70, 20 if legend_pos != "right" else 190, 40, 50
    img = Image.new("RGB", size, BG)
    d = ImageDraw.Draw(img)
    d.text((L, 8), title, font=F_TITLE, fill=INK)
    allv = np.concatenate([np.asarray(v, dtype=float) for _, v in series])
    lo, hi = float(allv.min()), float(allv.max())
    if hline0:
        lo, hi = min(lo, 0.0), max(hi, 0.0)
    if hi == lo:
        hi = lo + 1
    padv = (hi - lo) * 0.06
    lo, hi = lo - padv, hi + padv
    x0, x1 = float(xs[0]), float(xs[-1])
    pw, ph = w - L - R, h - T - B

    def P(x, v):
        return (L + (x - x0) / (x1 - x0) * pw, T + (hi - v) / (hi - lo) * ph)

    # grid and ticks
    for i in range(6):
        v = lo + (hi - lo) * i / 5
        y = P(x0, v)[1]
        d.line([(L, y), (L + pw, y)], fill=GRID)
        d.text((4, y - 7), f"{v:.3g}", font=F_SMALL, fill=INK)
    for i in range(6):
        x = x0 + (x1 - x0) * i / 5
        px = P(x, lo)[0]
        d.line([(px, T), (px, T + ph)], fill=GRID)
        d.text((px - 10, T + ph + 4), f"{x:.4g}", font=F_SMALL, fill=INK)
    if hline0 and lo < 0 < hi:
        y = P(x0, 0)[1]
        d.line([(L, y), (L + pw, y)], fill=(150, 150, 150))
    if marks:
        for mx, mlab in marks:
            px = P(mx, lo)[0]
            d.line([(px, T), (px, T + ph)], fill=(170, 170, 170), width=1)
            d.text((px + 3, T + 2), mlab, font=F_SMALL, fill=(110, 110, 110))
    d.rectangle([L, T, L + pw, T + ph], outline=(150, 150, 150))
    d.text((L + pw // 2 - 40, h - 22), xlabel, font=F_LABEL, fill=INK)
    d.text((L, T - 18), ylabel, font=F_SMALL, fill=(90, 90, 90))
    for i, (lab, vals) in enumerate(series):
        col = SERIES[i % len(SERIES)]
        pts = [P(x, v) for x, v in zip(xs, vals)]
        d.line(pts, fill=col, width=2)
        if legend_pos == "right":
            ly = T + 6 + i * 22
            d.line([(L + pw + 14, ly + 8), (L + pw + 38, ly + 8)], fill=col, width=3)
            d.text((L + pw + 44, ly), lab, font=F_LABEL, fill=INK)
    return img


def source_paths(p, tile, rows, title, scale=6, U=None, V=None):
    """The scanlines' paths through the (tiled) source texture, in source-pixel space."""
    if U is None:
        U, V = wm.coords(p)
    n = tile.shape[0]
    Uf, Vf = U / 65536.0, V / 65536.0
    sel_u = np.concatenate([Uf[j] for j in rows])
    sel_v = np.concatenate([Vf[j] for j in rows])
    umin, umax = np.floor(sel_u.min() / n) * n, np.ceil(sel_u.max() / n) * n
    vmin, vmax = np.floor(sel_v.min() / n) * n, np.ceil(sel_v.max() / n) * n
    # keep the picture a sane size
    span = max(umax - umin, vmax - vmin)
    scale = max(2, int(1000 / span))
    tw, th = int((umax - umin) * scale), int((vmax - vmin) * scale)
    # tiled texture background, faded
    tex = wm.to_rgb(tile)
    reps_x, reps_y = int((umax - umin) / n), int((vmax - vmin) / n)
    big = np.tile(tex, (reps_y, reps_x, 1))
    bg = Image.fromarray(big).resize((tw, th), Image.NEAREST)
    bg = Image.blend(bg, Image.new("RGB", bg.size, BG), 0.55)
    d = ImageDraw.Draw(bg)
    for i in range(reps_x + 1):
        d.line([(i * n * scale, 0), (i * n * scale, th)], fill=(90, 90, 90), width=1)
    for i in range(reps_y + 1):
        d.line([(0, i * n * scale), (tw, i * n * scale)], fill=(90, 90, 90), width=1)

    def P(u, v):
        return ((u - umin) * scale, (v - vmin) * scale)

    for idx, j in enumerate(rows):
        t = idx / max(1, len(rows) - 1)
        col = (int(230 * (1 - t) + 30 * t), int(60 + 60 * t), int(50 * (1 - t) + 220 * t))
        pts = [P(u, v) for u, v in zip(Uf[j][::4], Vf[j][::4])]
        d.line(pts, fill=col, width=2)
        x, y = P(Uf[j][0], Vf[j][0])
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=col)
    # the left-edge curve: where each line starts
    starts = [P(Uf[j][0], Vf[j][0]) for j in range(0, U.shape[0], 2)]
    d.line(starts, fill=(0, 0, 0), width=2)
    pad, top = 10, 34
    sheet = Image.new("RGB", (tw + 2 * pad, th + top + pad), BG)
    sheet.paste(bg, (pad, top))
    ImageDraw.Draw(sheet).text((pad, 8), title, font=F_TITLE, fill=INK)
    return sheet


def magnification(U, V, title, scale=1):
    """Screen pixels per source pixel (1/sqrt|J|), as a colour map with a key."""
    Uf, Vf = U / 65536.0, V / 65536.0
    dux = np.gradient(Uf, axis=1)
    duy = np.gradient(Uf, axis=0)
    dvx = np.gradient(Vf, axis=1)
    dvy = np.gradient(Vf, axis=0)
    det = np.abs(dux * dvy - duy * dvx)
    mag = 1.0 / np.sqrt(np.maximum(det, 1e-6))
    lm = np.log2(np.clip(mag, 0.25, 64))
    t = (lm - np.log2(0.25)) / (np.log2(64) - np.log2(0.25))
    # simple perceptual-ish ramp: dark blue -> teal -> yellow
    stops = np.array([[30, 30, 90], [30, 120, 160], [90, 190, 120], [250, 230, 80]], float)
    pos = t * (len(stops) - 1)
    i0 = np.clip(np.floor(pos).astype(int), 0, len(stops) - 2)
    f = (pos - i0)[..., None]
    rgb = stops[i0] * (1 - f) + stops[i0 + 1] * f
    img = Image.fromarray(rgb.astype(np.uint8))
    if scale != 1:
        img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    pad, top, keyh = 10, 34, 46
    sheet = Image.new("RGB", (img.width + 2 * pad, img.height + top + keyh + pad), BG)
    sheet.paste(img, (pad, top))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 8), title, font=F_TITLE, fill=INK)
    ky = top + img.height + 10
    kw = img.width
    for x in range(kw):
        tt = x / (kw - 1)
        pp = tt * (len(stops) - 1)
        k0 = min(int(pp), len(stops) - 2)
        ff = pp - k0
        c = tuple(int(v) for v in stops[k0] * (1 - ff) + stops[k0 + 1] * ff)
        d.line([(pad + x, ky), (pad + x, ky + 12)], fill=c)
    for val in (0.25, 1, 4, 16, 64):
        tt = (np.log2(val) + 2) / 8
        x = pad + tt * (kw - 1)
        d.line([(x, ky + 12), (x, ky + 17)], fill=INK)
        d.text((x - 8, ky + 18), f"{val:g}", font=F_SMALL, fill=INK)
    return sheet, mag


def per_line_terms(p):
    """Per-scanline values of the outer-loop registers, as the code steps them."""
    x, y = p["x"], p["y"]
    xi, yi, xs, ys = p["xi"], p["yi"], p["xs"], p["ys"]
    xss, yss = p["xss"], p["yss"]
    rows = []
    for j in range(wm.H):
        rows.append((x / 65536, y / 65536, (xi >> 8) / 65536, (yi >> 8) / 65536,
                     (xs >> 8) / 65536, (ys >> 8) / 65536))
        x += xs >> 8
        y += ys >> 8
        xs += xss
        ys += yss
        xi += p["xis"]
        yi += p["yis"]
        xss += p["xsss"]
        yss += p["ysss"]
    return np.array(rows)


def gif(frames, name, ms):
    imgs = [Image.fromarray(wm.to_rgb(f)).resize((wm.W // 2, wm.H // 2), Image.LANCZOS)
            .convert("P", palette=Image.ADAPTIVE, colors=96) for f in frames]
    path = os.path.join(OUT, name)
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=ms, loop=0, optimize=True)
    print("wrote", path, os.path.getsize(path) // 1024, "KB")


# =========================================================================== warp6

def warp6():
    tile = wm.source_tile(6)
    p = wm.params(6, 0)

    # the source tile
    t = tile_img(tile, 32)
    t3 = Image.fromarray(np.tile(wm.to_rgb(tile), (3, 3, 1))).resize((256, 256), Image.NEAREST)
    save(labelled([t, t3], ["the 8x8 tile (LFSR noise + red cross)", "how it repeats (3x3)"], 2,
                  "warp6 source: 64 pixels from a shift-register generator"), "w6_tile.png")

    # the frame, nearest vs bilinear
    U, V = wm.coords(p)
    f = wm.render(p, tile, U, V)
    save(frame_img(f, 2), "w6_frame.png")
    fn = wm.render(p, tile, U, V, nearest=True)
    crop = (0, 0, 120, 80)
    a = frame_img(fn).crop(crop).resize((360, 240), Image.NEAREST)
    b = frame_img(f).crop(crop).resize((360, 240), Image.NEAREST)
    save(labelled([a, b], ["nearest pixel (warp1/2 style)", "bilinear, as warp6 draws it"], 2,
                  "top-left 120x80 of the frame, 3x"), "w6_bilinear.png")

    # term-by-term build-up, as pictures and as the source grid
    names = ["affine: xi, yi per pixel; xs, ys per line",
             "+ xii, yii (increment changes along the line)",
             "+ xss, yss, xis, yis (step/increment change per line)",
             "+ xsss, ysss (the full warp6)"]
    pics, grids = [], []
    for order in range(4):
        Uo, Vo = wm.coords(p, order)
        fo = wm.render(p, tile, Uo, Vo)
        pics.append(frame_img(fo))
        grids.append(isolines(fo, Uo, Vo, 8, scale=1))
    save(labelled(pics, [f"{i}: {n}" for i, n in enumerate(names)], 2,
                  "warp6 built up one term at a time (ctr = 0)"), "w6_build.png")
    save(labelled(grids, [f"{i}: {n}" for i, n in enumerate(names)], 2,
                  "the same, with the source grid: red = u (columns), blue = v (rows); thick = tile edge"),
         "w6_build_grid.png")
    save(isolines(f, U, V, 8, scale=2), "w6_grid.png")

    # paths through the texture
    rows = list(range(0, 240, 24)) + [239]
    save(source_paths(p, tile, rows, "warp6: scanlines 0, 24, ... 239 traced through the tiled source "
                      "(dot = x = 0; black = left edge)"), "w6_paths.png")

    # magnification
    sheet, mag = magnification(U, V, "warp6: screen pixels per source pixel (log scale)", 1)
    save(sheet, "w6_magnify.png")
    print(f"warp6 magnification: min {mag.min():.2f} max {mag.max():.2f} "
          f"at (0,0) {mag[0, 0]:.2f}, (359,0) {mag[0, 359]:.2f}, (0,239) {mag[239, 0]:.2f}, "
          f"(359,239) {mag[239, 359]:.2f}")

    # outer-loop registers per line
    terms = per_line_terms(p)
    js = np.arange(wm.H)
    save(chart([("x start (px)", terms[:, 0]), ("y start (px)", terms[:, 1])], js,
               "warp6: where each scanline starts in the source", "scanline", "source pixels"),
         "w6_starts.png")
    save(chart([("xi (px/pixel)", terms[:, 2]), ("yi (px/pixel)", terms[:, 3]),
                ("xs>>8 (px/line)", terms[:, 4]), ("ys>>8 (px/line)", terms[:, 5])], js,
               "warp6: the per-line steps and per-pixel increments", "scanline", "source pixels"),
         "w6_steps.png")

    # scrolling
    film = [frame_img(wm.render(wm.params(6, c), tile)) for c in (0, 16, 32, 48)]
    save(labelled(film, [f"ctr = {c}" for c in (0, 16, 32, 48)], 2,
                  "warp6 over time: only x, y move (1/8 and 1/4 source pixel a frame)"), "w6_scroll.png")
    gif([wm.render(wm.params(6, c), tile) for c in range(64)], "w6_anim.gif", 17)

    # numbers for the doc
    print("warp6 corners (u, v in source px):")
    for (yy, xx) in ((0, 0), (0, 359), (239, 0), (239, 359)):
        print(f"  ({xx},{yy}): u {U[yy, xx] / 65536:.3f} v {V[yy, xx] / 65536:.3f}")


# =========================================================================== warp7

def warp7():
    tile = wm.source_tile(7)
    save(labelled([tile_img(tile, 16),
                   Image.fromarray(np.tile(wm.to_rgb(tile), (3, 3, 1))).resize((256, 256), Image.NEAREST)],
                  ["the 16x16 llama tile", "how it repeats (3x3)"], 2, "warp7 source: llama.hex"),
         "w7_tile.png")

    # the triangle wave and the four parameters it drives
    cs = np.arange(0, 2049)
    tt = np.array([wm.triangle(c) for c in cs])
    save(chart([("t", tt)], cs, "warp7: t = |(ctr & 2047) - 1023| - 511", "ctr (frames)", "t",
               size=(760, 300), marks=[(512, "t=0"), (1023, "t=-511"), (1535, "t=0")]),
         "w7_triangle.png")
    vals = [wm.params(7, c) for c in cs]
    save(chart([("xi = t*30<<9", [v["xi"] / 2 ** 24 for v in vals]),
                ("yi = t*20<<8", [v["yi"] / 2 ** 24 for v in vals]),
                ("xs = t*15<<8", [v["xs"] / 2 ** 24 for v in vals]),
                ("ys = t*23<<9", [v["ys"] / 2 ** 24 for v in vals])], cs,
               "warp7: the first-order terms follow t (source pixels per pixel / per line)",
               "ctr (frames)", "source pixels"), "w7_params.png")

    # filmstrip over one period
    cl = list(range(0, 2048, 256))
    film = [frame_img(wm.render(wm.params(7, c), wm.source_tile(7))) for c in cl]
    save(labelled(film, [f"ctr {c}: t = {wm.triangle(c)}" for c in cl], 4,
                  "warp7 over one 2048-frame period (about 34 s at 60 fps)"), "w7_film.png")

    # grids at three points of the wave
    picks = [512, 1023, 0]
    grids = []
    for c in picks:
        p = wm.params(7, c)
        U, V = wm.coords(p)
        grids.append(isolines(wm.render(p, tile, U, V), U, V, 16, scale=1, step=4))
    save(labelled(grids, [f"ctr {c}: t = {wm.triangle(c)}" for c in picks], 3,
                  "warp7 source grid, every 4th source pixel, at t = 0, -511 and 512 (red = u, blue = v; thick = tile edge)"), "w7_grid.png")

    # term build-up at t = 0 and at t = 512
    for c, nm in ((512, "w7_build_t0.png"), (0, "w7_build_t512.png")):
        p = wm.params(7, c)
        imgs = []
        for order in range(4):
            Uo, Vo = wm.coords(p, order)
            imgs.append(isolines(wm.render(p, tile, Uo, Vo), Uo, Vo, 16, scale=1, step=4))
        save(labelled(imgs, ["0: affine", "1: + xii, yii", "2: + xss, yss, xis, yis", "3: + xsss, ysss"],
                      2, f"warp7 term by term at ctr {c} (t = {wm.triangle(c)})"), nm)

    for c in (512, 0):
        p = wm.params(7, c)
        rows = list(range(0, 240, 24)) + [239]
        save(source_paths(p, tile, rows, f"warp7, ctr {c} (t = {wm.triangle(c)}): scanlines through the "
                          "tiled llama"), f"w7_paths_{c}.png")
        U, V = wm.coords(p)
        sheet, mag = magnification(U, V, f"warp7, ctr {c} (t = {wm.triangle(c)}): screen px per source px", 1)
        save(sheet, f"w7_magnify_{c}.png")
        print(f"warp7 ctr {c}: magnification min {mag.min():.2f} max {mag.max():.2f}")

    # warp6's numbers vs warp7's: the same llama under warp6's static parameters
    p6 = wm.params(6, 0)
    p6_llama = dict(p6, tile=16)
    a = frame_img(wm.render(p6_llama, tile))
    b = frame_img(wm.render(wm.params(7, 512), tile))
    c = frame_img(wm.render(wm.params(7, 0), tile))
    save(labelled([a, b, c], ["warp6's parameters, llama tile", "warp7, t = 0", "warp7, t = 512"], 3,
                  "what warp7 changed: the same tile under both parameter sets"), "w7_vs_w6.png")

    gif([wm.render(wm.params(7, c), tile) for c in range(0, 2048, 16)], "w7_period.gif", 50)
    gif([wm.render(wm.params(7, c), tile) for c in range(400, 520)], "w7_realtime.gif", 17)


if __name__ == "__main__":
    warp6()
    warp7()
