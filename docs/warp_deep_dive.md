# Inside the warp: warp6 and warp7, line by line

This is a close reading of the last two stages of Jeff Minter's LLAMA warp tutorial ("Usage and
Optimisation of your LLAMA", in the SDK at `doc/tutorial/optimize`):

- `tutorial/warp6.a` draws the finished warp with fixed parameters.
- `tutorial/warp7.a` is the same code with a different source tile and some parameters driven by
  the frame counter.

It explains the mathematics the code computes, how the code computes it, and what each parameter
does to the picture.

Every picture here comes from `tools/warp_model.py`, a model of the code in integer arithmetic.
It reproduces the Nuance emulator's output bit for bit: four frame dumps (warp6 at frame counter
52 and 56, warp7 at 180 and 441) agree in all 69,760 pixels outside WarpTest's panel. The model
also covers warps 1 to 5, checked the same way against two dumps of each. Run
`tools/warp_figures.py` to remake the pictures. `tools/warp_explorer.html` (built by
`tools/build_explorer.py`) is the same model in a web page, for all seven warps, with each stage
of the pixel loop shown for the whole frame.

Contents:
1. [What a warp is](#1-what-a-warp-is)
2. [warp6: the source tile](#2-warp6-the-source-tile)
3. [warp6: the parameters and their fixed-point formats](#3-warp6-the-parameters-and-their-fixed-point-formats)
4. [warp6: the loops, and the formula they compute](#4-warp6-the-loops-and-the-formula-they-compute)
5. [warp6: what each term does to the picture](#5-warp6-what-each-term-does-to-the-picture)
6. [warp6: the bilinear inner loop, packet by packet](#6-warp6-the-bilinear-inner-loop-packet-by-packet)
7. [warp6: output, DMA and timing](#7-warp6-output-dma-and-timing)
8. [warp7: setting the parameters in motion](#8-warp7-setting-the-parameters-in-motion)
9. [After the tutorial: the same warp as an Object List object](#9-after-the-tutorial-the-same-warp-as-an-object-list-object)

---

## 1. What a warp is

A warp fills the screen by reading a small source image (here 8x8 or 16x16 pixels, repeating
forever in both directions) at a position that changes from pixel to pixel. For every screen
pixel (k, j) (column k, scanline j) the code works out a source position (u, v) and writes the
source colour found there.

- If (u, v) were just (k, j) scaled, the result would be the tile, enlarged.
- If (u, v) moved along straight, evenly spaced lines, it would be the tile enlarged, rotated
  and sheared (an affine map: tutorial stages 1-5).
- warp6 lets the steps themselves change as the code goes along a line and down the screen.
  Straight lines in the source then become curves on the screen.

The work per pixel is tiny. The code never evaluates a formula for (u, v): it only adds. Each
pixel's position is the previous one plus an increment, and the increment is itself stepped by
another increment. That is forward differencing, the standard way to step a polynomial with
additions alone, and it is what lets the inner loop run in 8 clock ticks a pixel.

## 2. warp6: the source tile

![the warp6 source tile](warps/w6_tile.png)

warp6 makes its 8x8 source when it starts:

```
    mv_s    #$a3000000,r2           ;This is the mask
    mv_s    #$b3725309,r0           ;A random seed
    ...
cl_srceb:
    btst    #0,r0                   ;Check bit zero of the current seed
    bra eq,nxor                     ;Do not xor with the mask if it ain't set
    lsr #1,r0                       ;Always shift the mask, whatever happens   (delay slot)
    dec rc0                         ;dec the loop counter                    (delay slot)
    eor r2,r0                       ;If that bit was 1, xor in the mask
nxor:
    bra c0ne,cl_srceb               ;loop for all the pixels
    st_s    r0,(r1)                 ;store the pixel                          (delay slot)
    add #4,r1                       ;point to next pixel address             (delay slot)
```

- **A shift-register generator** (the "Graphics Gems 1" generator of the comment). Each step shifts
  the 32-bit word right by one bit, and XORs in `$a3000000` when the bit that fell out was 1.
  That is a Galois LFSR. `$A3000000` is the 32-bit entry of the Gems table of maximal-length masks.
- **How the code is laid out.** An MPE branch has two delay slots, so the `lsr` and `dec` after
  `bra eq` always run. The `eor` runs only when the branch is not taken.
- **Each 32-bit word is one pixel**: Y in bits 31-24, Cr in 23-16, Cb in 15-8. The tile is noise
  in every colour.
- **The cross.** A second loop paints row 4 (`buffer+32*4`) and column 4 (`buffer+16`) red
  (`$51f05a00`). The cross is there so you can follow the tile's edges through the warp.

The tile lives in the MPE's own data RAM at `$20100000`, the first 64 longs of `buffer`.

## 3. warp6: the parameters and their fixed-point formats

The bilinear address unit reads the tile through `uv` and `xy`:

```
    st_s    #buffer,uvbase
    st_s    #buffer,xybase
    st_s    #$104dd008,uvctl
    st_s    #$104dd008,xyctl
    st_s    #$10400000,linpixctl
```

`$104dd008` decoded (NUON architecture manual, `xyctl`/`uvctl`):

| Bits | Value | Meaning |
|---|---|---|
| 28 | 1 | CH-NORM: on load, 128 is subtracted from Cr and Cb, so they are signed |
| 26-24 | 0 | binary point: the index registers are 16.16 |
| 23-20 | 4 | pixel type 4: 32 bits a pixel |
| 19-16 | 13 | x tile: the mask is `$FFFF0000 << (16 - 13)`, so only the low 3 bits of the integer part survive and u wraps every 8 pixels |
| 15-12 | 13 | y tile: the same for v |
| 10-0 | 8 | width: 8 pixels a row |

So the address of a source pixel is `buffer + ((v>>16 & 7) * 8 + (u>>16 & 7)) * 4`. The tile
repeats on its own: no code ever wraps a coordinate.

The parameters, as `drawframe` sets them:

| Register | Value | Format | In source pixels | What it is |
|---|---|---|---|---|
| x | `ctr << 13` | 16.16 | ctr / 8 | where line 0 starts (u) |
| y | `ctr << 14` | 16.16 | ctr / 4 | where line 0 starts (v) |
| xi | `$300000` | 8:24 | 0.1875 | u step from one pixel to the next |
| yi | `$180000` | 8:24 | 0.09375 | v step from one pixel to the next |
| xii | `-$40` | 16.16 | −0.000977 | added to xi after every pixel |
| yii | `-$10` | 16.16 | −0.000244 | added to yi after every pixel |
| xs | `$c0000` | 8:24 | 0.046875 | u step from one line to the next |
| ys | `$140000` | 8:24 | 0.078125 | v step from one line to the next |
| xss | `-$1000` | 8:24 | −0.000244 | added to xs after every line |
| yss | `-$1c00` | 8:24 | −0.000427 | added to ys after every line |
| xis | `-$300` | 8:24 | −0.0000458 | added to xi after every line |
| yis | `-$40` | 8:24 | −0.0000038 | added to yi after every line |
| xsss | `$40` | 8:24 | 0.0000038 | added to xss after every line |
| ysss | `$22` | 8:24 | 0.0000020 | added to yss after every line |

The 8:24 format is Jeff's own choice (his words: "I have given some of the parameters more bits
of fraction"). Those registers only change once a line. A per-line change of a few millionths of a
pixel would be lost in 16 fraction bits but adds up over 240 lines. Each line, xi, yi, xs and ys
are shifted down to 16.16 (`asr #8`) for use.

Comments in the source: x and y are "half a source pixel a frame" (a comment left over from an
earlier stage). With `lsl #13` and `lsl #14` they move 1/8 and 1/4 of a source pixel a frame.
xsss and ysss are commented "guess" and "it's obvious really".

## 4. warp6: the loops, and the formula they compute

The outer loop (one pass per scanline):

```
warp_outer:
    push v2 / v3 / v4 / v6 / v7     ; keep x, y, xi, yi (8:24), ... for the end of the line
    asr #8,xi                       ; 8:24 -> 16:16 for the inner loop
    asr #8,yi
    ... inner loop: 64 pixels at a time, until 360 are done ...
    pop v7 / v6 / v4 / v3 / v2      ; x, y, xi, yi back to the line's start values
    asr #8,xs,r0                    ; r0 = xs in 16:16
    asr #8,ys,r1
    add #1,desty
    add r0,x                        ; x += xs
    add r1,y                        ; y += ys
    add xss,xs                      ; xs += xss
    add yss,ys
    add xis,xi                      ; xi += xis
{   add yis,yi
    dec rc1 }
    jmp c1ne,warp_outer
    add xsss,xss                    ; (delay slot) xss += xsss
    add ysss,yss                    ; (delay slot)
```

The inner loop, per pixel: write the colour at (u, v), then

```
    u += xi        v += yi
    xi += xii      yi += yii
```

Written out, with xi₀ = XIⱼ >> 8 (that line's starting increment, 16.16):

```
    u(k, j) = Xⱼ + k·xi₀ + xii · k(k−1)/2
    v(k, j) = Yⱼ + k·yi₀ + yii · k(k−1)/2
```

Down the screen:

```
    XIⱼ = XI₀ + j·xis                                  (linear in j)
    XSⱼ = XS₀ + j·XSS₀ + xsss · j(j−1)/2               (quadratic in j)
    Xⱼ  = X₀ + Σ(m<j) XSₘ>>8                            (cubic in j)
        ≈ X₀ + j·XS₀/256 + XSS₀/256 · j(j−1)/2 + xsss/256 · j(j−1)(j−2)/6
```

All together, u is a polynomial in the screen position:

```
    u(k, j) = X₀ + a₁·j + a₂·j² + a₃·j³      (where the line starts: the "left edge")
            + (b₀ + b₁·j)·k                  (the per-line increment, tilted by xis)
            + c·k²                           (xii: the curve along the line)
```

v has the same form. u and v are cubic down the screen and quadratic across it, with one
cross term, k·j, from xis and yis.

The code gets this exactly, in integer arithmetic, with nothing but additions. The only rounding
is the `asr #8` from 8:24 to 16:16, and the model reproduces it.

Some numbers for warp6 at ctr = 0 (u, v in source pixels):

| Screen | u | v |
|---|---|---|
| (0, 0) | 0.000 | 0.000 |
| (359, 0) | 4.558 | 17.968 |
| (0, 239) | 12.829 | 11.072 |
| (359, 239) | 13.459 | 28.711 |

The whole 360x240 screen covers only about 29 x 29 source pixels: under four tiles each way.
On average each source pixel is enlarged about 10 times.

![warp6, one frame](warps/w6_frame.png)

### The fold

On line 0, u starts at 0 and grows by 0.1875 a pixel, but the step shrinks by 0.000977 every
pixel. At pixel k = 0.1875 / 0.000977 = **192** the step reaches zero, and after that u runs
backwards: line 0 goes out to u ≈ 18 and comes back to u ≈ 4.6. The screen to the right of the
turning point shows the source again, mirrored.

The same happens on every line, at a place that moves as xi and xii change down the screen. The
turn in v would come at k = 384, off the screen.

Where the map turns round it is "folded". A sheet of rubber laid on the tiled texture and creased
there. Along the crease the map squeezes a sliver of source into a wide band of screen, so the
enlargement there goes towards infinity. This is the yellow ridge in the enlargement map below,
and the mirror-like symmetry in warp6's pictures.

![warp6 enlargement](warps/w6_magnify.png)

The scanlines' paths through the texture show it directly. Each coloured curve is one screen
line (every 24th), drawn in source space over the repeating tile:

![warp6 scanline paths](warps/w6_paths.png)

- Each line is a parabola (the k² term).
- The dots, where the lines start, follow the black "left edge" curve (cubic in j).
- The parabolas bend back: that is the fold.

### The per-line registers

![where the lines start](warps/w6_starts.png)

![the per-line steps](warps/w6_steps.png)

- xi falls slowly (xis), yi hardly moves (yis is tiny).
- xs and ys are curves: xss and yss change them, and xsss and ysss bend xss and yss in turn.
  That is the cubic part.

## 5. warp6: what each term does to the picture

The same frame, built up one group of terms at a time (`coords(p, order)` in the model):

![warp6 built term by term](warps/w6_build.png)

With the source grid drawn on (red: where u crosses a whole source pixel; blue: v; thick: a tile
edge every 8 pixels):

![warp6 built term by term, with the grid](warps/w6_build_grid.png)

0. **Affine (xi, yi, xs, ys).** Straight, evenly spaced grid lines. The tile is enlarged about
   5x across and 10x down, and sheared. This is all tutorial stages 1-5 could do.
1. **+ xii, yii.** The spacing along each line changes: the grid lines become parabolas, and the
   fold appears (u turns round at k = 192).
2. **+ xss, yss, xis, yis.** The step between lines changes too, and the per-pixel increment varies
   from line to line. The grid bends in both directions and closes into the elliptical pattern.
3. **+ xsss, ysss.** These change the change of the line step: small, but over 240 lines they move
   the bottom of the screen by several source pixels and open the ellipse up again.

The full grid at 2x:

![warp6 source grid](warps/w6_grid.png)

### Bilinear filtering

Each source pixel covers about 10 screen pixels, so nearest-pixel sampling (stages 1-2) would show
blocks. warp6 blends the four source pixels around (u, v) by the fractional parts of u and v:

![nearest vs bilinear](warps/w6_bilinear.png)

### Motion

Only x and y change from frame to frame: the texture slides under a fixed warp, 1/8 of a source
pixel to the right and 1/4 down each frame. The picture repeats every 64 frames (8 pixels at 1/8)
and loops seamlessly:

![warp6 animation](warps/w6_anim.gif)

![warp6 frames 0, 16, 32, 48](warps/w6_scroll.png)

## 6. warp6: the bilinear inner loop, packet by packet

The MPE issues one **packet** per clock: up to one instruction each for the ALU, the multiplier
(MUL), the register unit (RCU, which also drives the `ru`/`rv`/`rx`/`ry` index registers), the
memory unit and the branch unit. Instructions inside `{ }` share a packet.

The loop does a full bilinear blend in **8 packets a pixel**. The tutorial page "Adding Extra
Functionality" tells how Jeff found room for xii and yii without a ninth packet.

### What the hardware does

- **`ld_p (uv),Vn`** reads the pixel at the integer parts of (ru, rv), wrapped by the tile mask,
  into a vector register as 2.14 "small vector" values:
  - Y = P[31:24] << 6;
  - Cr = (P[23:16] − 128) << 6 and Cb the same, because CH-NORM is on.
- **`mul_p ru,Vj,>>#14,Vk`** multiplies Y, Cr and Cb by the top 14 bits of ru's fraction, as a 2.14
  weight fu (0 to almost 1.0). `rv` works the same way with fv. The shift is written 14 under
  `.revision 19`; it is 30 in today's syntax, which is why the warps need `llama -r19`.
- **`addr`** adds to an index register: `addr #1,ru` moves one whole pixel under `-r19`, and
  `addr xi,rx` adds a 16.16 register.
- **`st_p`** saturates the 2.14 values back to 0-255 (chroma −128..127, then +128) and stores
  32 bits.

### Two address generators

The loop uses both address generators on the same tile:
- `uv` holds (u, v) of the current pixel. Its fractions supply the weights.
- `xy` runs one pixel ahead and fetches the next pixel's four neighbours.

Call the four source pixels around (u, v):

```
    a b        a = (u, v)      b = (u+1, v)
    c d        c = (u, v+1)    d = (u+1, v+1)
```

### Before the loop

The pre-loop fetches the first pixel's a, b, d, c through `uv`, sets `pixel2 = b − a`, steps `x`
one pixel ahead (x always holds the next pixel's u), and moves `ry` down a row so that `xy` points
at c.

### The loop

At the top of the loop for pixel n:
- pixel = a, pixel2 = b − a, pixel3 = c, pixel4 = d;
- ru, rv = (uₙ, vₙ);
- rx = uₙ, ry = vₙ + 1;
- x = uₙ₊₁.

| # | MUL | ALU | RCU | MEM / other |
|---|---|---|---|---|
| 1 | `pixel2 = (b−a)·fu` | `pixel4 = d − c` | `ry += yi` | `pixel5 = a` (mv_v) |
| 2 | `pixel4 = (d−c)·fu` | `pixel = a − c` | `rx += xi` | `ru = x` (st_s: ru now uₙ₊₁; the multiply read the old ru) |
| 3 | | `pixel = (a−c) + (b−a)·fu` | `ry −= 1` | load next **c** via `xy`; `dec rc0` |
| 4 | `dma_dbase += 4` (addm) | `pixel4 = (d−c)·fu − pixel` | `rx += 1` | load next **a** via `xy` |
| 5 | `pixel4 = pixel4 · fv` | `pixel5 = a + (b−a)·fu` | `rv += yi` | |
| 6 | | `xi += xii` | `ry += 1` | load next **b** via `xy`; `bra c0ne,bilerp` |
| 7 | `yi += yii` (addm) | `pixel5 += pixel4` | `rx −= 1` | load next **d** via `xy` (delay slot) |
| 8 | `x += xi` (addm) | `pixel2 = b − a` (next) | | `st_p pixel5` (delay slot) |

The result in packet 7 is the textbook blend, arranged so that each register is freed exactly
when it is needed:

```
    top    = a + (b − a)·fu
    bottom = c + (d − c)·fu
    out    = top + (bottom − top)·fv
```

Packets 3, 4, 6 and 7 already fetch the next pixel's four neighbours, while packets 1-5 still
work on this one. That overlap is the whole trick of stages 4-5.

Two details the formula in section 4 depends on:
- **xi and x.** xi is stepped (packet 6) before x is advanced with it (packet 8). So the step from
  uₙ₊₁ to uₙ₊₂ uses xiₙ₊₁ = xiₙ + xii, which is exactly `u = X + Σ xiₘ`.
- **Index wrap-around.** u and v are never wrapped by code. They grow (or shrink) without limit,
  and only the tile mask on the address reduces them to the tile. The fractions, and with them the
  weights, are not affected.

### Between 64-pixel chunks

The loop runs 64 pixels at a time, the most one DMA can carry. In `rts`'s delay slots
`pixel_gen` does `ld_s rv,y` and `sub xi,x`: that puts x and y back on the next pixel, which
undoes the loop's one-pixel lead. The next chunk carries on exactly, with no drift at the
boundaries.

warp5, the first pipelined version, has no `sub xi,x`. Its x stays one xi ahead at the end of
each chunk, so chunk c starts c steps late: u at screen pixel k is `x + (k + k/64)·xi`. The
Nuance dumps of warp5 show it, and the model matches them only with this term: there is a small
jump in the picture at x = 64, 128, 192, 256 and 320. (y needs no fix in warp5, as it isn't
stepped ahead.)

## 7. warp6: output, DMA and timing

- **Two output buffers.** Pixels go to one of two 256-byte line buffers (`out_buffer` toggles
  between 0 and 256 with `eor #1,<>#-8`).
- **Double-buffered DMA.** Each full buffer is sent to the screen in SDRAM by main-bus DMA, as one
  64x1 rectangle. Before launching one, the code waits until the DMA unit isn't pending and has at
  most one transfer active. So one buffer is always free to draw into while the other is written
  out.
- **Three screens.** The frame goes into one of three 360x240 screens at `$40008000` and up.
  `SetVidBase` hands it to the display.

Speed:
- **Inner loop.** 360 × 240 pixels at 8 ticks is 691,200 ticks a frame, about 12.8 ms at the
  Aries 2's 54 MHz.
- **With the line and chunk overhead,** WarpTest measures about **15.2 ms** a frame on a DVD-N501
  (NOTES.md: warp6 15,200 µs, warp7 15,224 µs), which is 60 fps with vsync.
- **The warps read no tables.** Everything above is adds, `mul_p` and the address unit.

## 8. warp7: setting the parameters in motion

warp7 is warp6 with three changes. The inner loop and the outer loop are the same code, word for
word (`diff tutorial/warp6.a tutorial/warp7.a`).

| | warp6 | warp7 |
|---|---|---|
| Source | 8x8 noise + red cross, made at start-up | `llama.hex`: a 16x16 llama, included as data |
| uvctl / xyctl | `$104dd008`: tile 13 (8 pixels), width 8 | `$104cc010`: tile 12 (16 pixels), width 16 |
| x per frame | `ctr << 13` (1/8 px) | `ctr << 15` (1/2 px) |
| xi, yi, xs, ys | constants | from a triangle wave of ctr (below) |
| xii, yii | −$40, −$10 | −$20, −$60 |
| yis | −$40 | −$2c0 |
| xss, yss, xis, xsss, ysss | | the same |

![the llama tile](warps/w7_tile.png)

### The triangle wave

```
    ld_s    ctr,xi
    bits    #10,>>#0,xi        ; t = ctr & 2047
    sub     #$3ff,xi
    abs     xi                 ; |t − 1023|
    sub     #$1ff,xi           ; t = |(ctr & 2047) − 1023| − 511
```

- **Range and period.** t runs from 512 (ctr = 0) down to −511 (ctr = 1023) and back up to 513
  (ctr = 2047). It is a triangle with a period of 2048 frames, about 34 s at 60 fps.
- **Linear, not sinusoidal.** It moves at a constant 1 per frame and turns sharply at the ends.
- **No table needed.** One `bits`, two `sub`s and an `abs`, so the warp needs no sine table.

![the triangle wave](warps/w7_triangle.png)

t then scales the four first-order terms, each with its own factor:

```
    mul #30,xi,>>#-9,xi        ; xi = t·30·512     (8:24)  -> ±0.469 px per pixel
    mul #20,yi,>>#-8,yi        ; yi = t·20·256     (8:24)  -> ±0.156
    mul #15,xs,>>#-8,xs        ; xs = t·15·256     (8:24)  -> ±0.117 px per line
    mul #23,ys,>>#-9,ys        ; ys = t·23·512     (8:24)  -> ±0.359
```

A negative shift on the scalar `mul` is a shift left.

![the four parameters against ctr](warps/w7_params.png)

All four go through zero together at t = 0 and change sign together. So in a 2048-frame cycle the
warp goes:
- from a dense, finely repeated grid of llamas (t = 512: 2.6-2.9 screen pixels per source pixel,
  about 8-10 llamas across);
- through a hugely magnified, smeared picture (t = 0);
- to the same dense grid mirrored (t = −511, where u and v run the other way);
- and back.

![warp7 over one period](warps/w7_film.png)

### What stays fixed

The second- and third-order terms (xii, yii, xss, yss, xis, yis, xsss, ysss) don't follow t. So:

- **At t = ±512**, the first-order terms dominate. The map is nearly affine, a gently bent grid,
  and the llamas are small and nearly evenly spaced. The fold in v comes at k = yi/|yii| ≈ 107:
  that is the arch the blue lines make at t = 512.
- **At t = 0**, the first-order terms vanish and only the curvature is left:
  - u = x + xii·k(k−1)/2 + ...: the whole screen covers only about 36 x 105 source pixels;
  - the map is a pure parabola, a few tiles stretched over the whole screen, folded in on
    itself.

![warp7 grid at t = 0, -511, 512](warps/w7_grid.png)

Term by term at t = 512 (first) and t = 0 (second): at t = 512 the curvature terms only bend an
almost regular grid; at t = 0 they are the whole picture.

![warp7 term by term, t = 512](warps/w7_build_t512.png)

![warp7 term by term, t = 0](warps/w7_build_t0.png)

The scanline paths at the two extremes:

![warp7 paths at t = 512](warps/w7_paths_0.png)

![warp7 paths at t = 0](warps/w7_paths_512.png)

And the enlargement maps:

![warp7 enlargement, t = 512](warps/w7_magnify_0.png)

![warp7 enlargement, t = 0](warps/w7_magnify_512.png)

### warp6's numbers vs warp7's

The same llama under warp6's fixed parameters and under warp7's:

![warp6 vs warp7 parameters](warps/w7_vs_w6.png)

### Motion

Two things move at once:
- **The scroll**, half a source pixel a frame across and a quarter down. That repeats every
  32 frames across and 64 down on the 16-pixel tile.
- **The slow breathing** of the triangle wave.

Real time (120 frames, ctr 400-519):

![warp7 in real time](warps/w7_realtime.gif)

One whole period, every 16th frame. The scroll is undersampled here (8 px a sample), so look at
the shape, not the motion:

![warp7 over a period](warps/w7_period.gif)

## 9. After the tutorial: the same warp as an Object List object

Jeff's Object List tutorial (`doc/tutorial/obj-list`, our `ObjList` repo) packages this warp as
subtype 2 of `ol_warps.s`. The page calls it "the warp that was developed in the Optimization
example". Its routine `smallwarp`, with the pixel loop `bilerp_warp`, is warp6/7 turned into a
renderer object:

- **The tile** (16x16) is DMA'd in from the address in the object (`object+36`), instead of being
  built in.
- **The parameters come from the 64-byte object**, all as 16.16:
  - u, v at +8/+12;
  - xi, yi at +16/+20;
  - xii:yii packed into one long at +24;
  - xs at +28 and ys at +40;
  - xss:yss packed at +44;
  - xis:yis packed at +48.
- **The third-order terms (xsss, ysss) are gone.**
- **Object List slices.** The OLR gives each MPE a horizontal slice of the screen, so `smallwarp`
  first steps u, v and the increments through the clipped rows and columns (`uyl`, `uxl`) to
  reach its slice's first pixel.

The same object, with a moving tile and a frame counter, is how the tutorial's `ol_demo2` examples
draw their warps. NUON effects built on the Object List Renderer inherit it from there.

---

## Credits and AI disclosure

- **The warp code and tutorial:** Jeff Minter, for VM Labs.
- **This analysis, the model (`tools/warp_model.py`), the figure script (`tools/warp_figures.py`),
  the explorer page (`tools/warp_explorer*.html`, `tools/build_explorer.py`) and all the pictures:** written by Claude (Anthropic's AI assistant) at Stephen Anderson's request.
  The model was checked against frame dumps from the Nuance emulator.
