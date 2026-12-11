# WarpTest

The seven stages of Jeff Minter's LLAMA warp tutorial in one NUON program, for timing them on real hardware and in emulators.

This is a modification of Jeff Minter's original tutorial series, "Usage and Optimisation of your LLAMA", from the VM Labs NUON SDK (`doc/tutorial/optimize`). The original code was written before the NUON had a BIOS and programs the video hardware directly, so it doesn't run on Aries chips (the NUON in retail players). This version is modified to run on Aries hardware, with the help of Claude, an AI assistant (see Credits and AI disclosure below).

The warp code is Jeff's. The only changes are the ones needed to run it under the BIOS and to put all seven stages in one program.

## What it shows

| Warp | Tutorial stage |
|---|---|
| 1 | Initial Implementation: tiles the screen with an 8x8 source tile |
| 2 | Mild Tweaking: double-buffered output DMA |
| 3 | Doing a Very Cool Thing: bilinear interpolation |
| 4 | Optimising the Innermost Loop |
| 5 | Deep Optimisation |
| 6 | Adding Extra Functionality |
| 7 | A 16x16 source tile, with some parameters varying over time |

The tutorial pages explain each stage. They are in the SDK at `doc/tutorial/optimize/llama.htm`.

## How the warp works

`docs/warp_deep_dive.md` explains warps 6 and 7 line by line, with pictures:
- the fixed-point formats;
- the polynomial the loops step by forward differences, and the fold;
- the 8-packet bilinear loop;
- what warp 7's triangle wave does.

The pictures come from `tools/warp_model.py`, a model of the warp code in integer arithmetic that matches the Nuance emulator's frames pixel for pixel. `tools/warp_figures.py` remakes them. `tools/warp_explorer.html` ([open it online](https://moparstephen.github.io/WarpTest/tools/warp_explorer.html)) is the same model in a web page for all seven warps: a slider for each register, run/pause/step controls for the frame counter, and each stage of the pixel loop shown for the whole frame. `tools/build_explorer.py` builds it from `warp_explorer.src.html`.

## Controls

| Button | Action |
|---|---|
| D-pad Left / Right | Previous / next warp |
| A | VSYNC on / off. On shows at most one new frame per field, as the tutorial does. Off shows each frame as soon as it is drawn (it may tear), so the frame rate isn't held to the fields |
| B | Panel on / off |
| C-Up | Aries 3 speed on / off (Aries 3 chips only) |

## The panel

```
WARP n  FPS n LOW n FLD n CHIP
<stage title>
DRAW n US  VSYNC ON/OFF
```

| Field | Meaning |
|---|---|
| FPS | Frames shown in the last second (60 fields) |
| LOW | The lowest FPS since the last change of warp or setting, counting only readings that start 2 s after the change. `--` means there is no reading yet |
| FLD | Fields between the last two frames shown |
| CHIP | A2 = Aries 2. A3C = Aries 3 running in Aries 2 mode. A3 = Aries 3 speed switched on |
| DRAW | The average time the warp's MPE took to draw a frame in the last second, in microseconds (BIOS `_TimeElapsed`) |

DRAW is the best number for comparing machines: it isn't rounded to whole fields. The tutorial gives its own timings in MPE ticks; at the Aries 2's 54 MHz, 1 µs is 54 ticks.

The panel is drawn by MPE 3 into each finished frame, so it adds a little to the time between frames but not to DRAW. B turns it off.

## Changes from the tutorial

`tutorial/` holds the warp sources as modified for Aries. `tutorial/aries_port.txt` says what changed:

- **Its own MPE:** each warp runs on an MPE of its own, from that MPE's RAM, not on MPE 3, which belongs to the BIOS.
- **No video hardware:** `video.s` no longer touches it. `SetVidBase` hands each finished frame to `main.c` and stops the MPE.
- **`main.c` runs on MPE 3:** it loads the warp, shows each frame through the BIOS, and keeps the warp's field counter up to date.
- **`warp1.a` to `warp7.a`:** only the segment lines, `.start` and the include of `video.def` changed.

Seven warps can't be linked into one program as they are: they all use the segment names `warpc` and `warpd`, and the same three symbols in `video.s`. At build time, `tools/mkwarps.py` writes a copy of each warp to `gen/` with those names numbered (`warp1c`, `w1_next`, ...). Nothing else changes.

The warps still draw into their three fixed screen buffers at `$40008000` in main-bus SDRAM, as in the tutorial.

## Building

You need the NUON SDK (`VMLABS` set, `%VMLABS%\bin` on the path) and Python 3.

```
build.bat
```

`build.bat` cleans, then builds `warptest.cof`, `cd_app.cof` and `NUON.CD`. From a Unix-style shell, delete `NUON.CD` and `cd_app.cof` first and run `gmake`: CreateNuonCD stops at a prompt if `NUON.CD` exists, and the SDK's `clean` uses cmd's `erase`.

The warps must be assembled with `llama -r19`, as the Makefile does. Without it, `addr #1,ru` doesn't step a whole pixel and the picture is garbage.

## Headless tests

`tools/run_test.sh <scratch dir>` builds a test variant in a scratch copy and runs it in the Nuance emulator on a hidden Windows desktop. Set `NUANCE` to the `Nuance.exe` to use. It runs each warp with VSYNC on, then off, for 4 s each. It writes one line per step to `warptest_log.txt` and dumps a frame from each step. `tools/ycc2png.py <dump> 360 240` turns a dump into a PNG.

The test defines are listed at the top of `testhooks.c`.

## Credits and AI disclosure

- **Warp code and tutorial:** Jeff Minter, for VM Labs. The warp routines in `tutorial/warp1.a` to `warp7.a` are his.
- **The Aries port** (the changes listed above, including the new `tutorial/video.s` and the frame loop in `main.c`): made with the help of Claude, Anthropic's AI assistant, under Stephen Anderson's direction.
- **The WarpTest program around it:** written by Claude, not by Stephen. That covers the panel, controls and timing in `main.c`, plus `testhooks.c`, the Makefile and everything in `tools/`. Stephen chose what it should do and tests it on real hardware.
- **The deep dive** (`docs/warp_deep_dive.md`, its pictures in `docs/warps/`, `tools/warp_model.py`, `tools/warp_figures.py`, `tools/warp_explorer*.html`, `tools/build_explorer.py`): written by Claude at Stephen's request.
