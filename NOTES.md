# WarpTest: readings

Started 2026-12-10, as a companion to SpeedTest: the N501 against Nuance on the tutorial's warps.

## How to read
- Use VSYNC on, and wait for LOW.
- DRAW is the number to compare. FPS and FLD come in whole fields.
- Burning a CD-R: NUON.CD is only about 118 KB. Add large padding files whose names sort before it, as for SpeedTest and Breakout.

## Readings

| Warp | N501 DRAW µs | N501 FPS | Nuance DRAW µs | Nuance FPS |
|---|---|---|---|---|
| 1 | 18,505 | 50 | 94,356 | 11 |
| 2 | 16,450 | 55 | 69,796 | 14 |
| 3 | 44,000 | 22 | 171,397 | 6 |
| 4 | 27,750 | 33 | 116,783 | 9 |
| 5 | 15,160 | 60 | 69,048 | 14 |
| 6 | 15,200 | 58 | 68,521 | 14 |
| 7 | 15,224 | 59 | 66,592 | 15 |

**The Nuance setup:** a local Nuance build with MPE cycle limiting and DMA timing, Aries 2, threads on. Headless run on 2026-12-10 (`tools/run_test.sh`), VSYNC on.

**What to watch for:**
- **The tutorial's own count for warp 5:** 814,398 ticks a frame, which is about 15,000 µs at 54 MHz. Nuance takes about 69,000 µs, and warps 2 and 5–7 all take about the same time there, although their inner loops differ a lot.
- **What that suggests:** Nuance's time is set by something other than the inner loop, probably DMA. The N501 numbers will show which is right.
