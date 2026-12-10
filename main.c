/*
 * main.c - WarpTest: the seven stages of Jeff Minter's LLAMA warp tutorial in one
 * NUON program, with a panel for timing them on real hardware and in emulators.
 *
 * This part runs on MPE 3 and does everything that needs the BIOS. The warp itself
 * runs on another MPE, from that MPE's own RAM (tutorial/warp1.a to warp7.a, made
 * linkable side by side by tools/mkwarps.py). Based on the tutorial's Aries main.c.
 *
 * Written by Claude (Anthropic's AI assistant) for Stephen Anderson; see README.md.
 *
 * Controls: D-pad Left / Right = previous / next warp, A = one frame per field on / off,
 * B = panel on / off, C-Up = Aries 3 speed on / off (Aries 3 chips only).
 */

#include <stdlib.h>
#include <string.h>
#include <nuon/bios.h>
#include <nuon/dma.h>
#include <nuon/mutil.h>
#include <nuon/video.h>
#include <nuon/mpe.h>
#include <nuon/joystick.h>
#include <nuon/msprintf.h>
#include <nuon/time.h>
#include "warptest.h"

/* these must match tutorial/SCRNDEFS.I */
#define SCREENWIDTH  360
#define SCREENHEIGHT 240
#define PIXELTYPE    4      /* 32 bit pixels */
#define SCREENFLAGS  (((SCREENWIDTH/8)<<16)|DMA_PIXEL_WRITE|DMA_CLUSTER_BIT|(PIXELTYPE<<4))

#define FIELDS_PER_SEC  60  /* NTSC */
#define NUM_WARPS       7

/* BIOS: 0 = Aries 2 compatible, 1 = Aries 3 (2x MPE clock) if possible. Returns the
 * previous mode, or -1 on an Aries 2. Not declared in the SDK headers. */
extern int _CompatibilityMode(int mode);

/* Colours: 32-bit Y Cr Cb Alpha */
#define CLR_BLACK   0x10808000
#define CLR_WHITE   0xeb808000
#define CLR_YELLOW  0xd2921100

/* What the linker and each warp's copy of video.s give us (see tools/mkwarps.py) */
#define WARP_EXTERNS(n) \
    extern long warp##n##c_start[], warp##n##c_size[], warp##n##d_start[], warp##n##d_size[]; \
    extern long w##n##_next[], w##n##_fieldcount[], w##n##_frame_done[];
WARP_EXTERNS(1) WARP_EXTERNS(2) WARP_EXTERNS(3) WARP_EXTERNS(4)
WARP_EXTERNS(5) WARP_EXTERNS(6) WARP_EXTERNS(7)

typedef struct
{
    long *code, *code_size, *data, *data_size;
    long *next, *fieldcount, *frame_done;
    const char *title;      /* DebugWS has upper case, digits and + , - . : ; < = > ? only */
} Warp;

#define WARP(n, title) { warp##n##c_start, warp##n##c_size, warp##n##d_start, warp##n##d_size, \
                         w##n##_next, w##n##_fieldcount, w##n##_frame_done, title }

static const Warp warps[NUM_WARPS] =
{
    WARP(1, "INITIAL IMPLEMENTATION"),
    WARP(2, "MILD TWEAKING"),
    WARP(3, "DOING A VERY COOL THING"),
    WARP(4, "OPTIMISING THE INNER LOOP"),
    WARP(5, "DEEP OPTIMISATION"),
    WARP(6, "ADDING EXTRA FUNCTIONALITY"),
    WARP(7, "16X16 TILE, MOVING PARAMS"),
};

/* copies of one vector in the warp's data RAM */
static long fields[4] __attribute__ ((aligned(16)));
static long done[4] __attribute__ ((aligned(16)));

static int mpe;
static int cur;             /* warp running, 0..6 */
static int chip_mode;       /* _CompatibilityMode(0) at boot: -1 = Aries 2 */
static int aries3_on;

/* Readings, as in SpeedTest: fps = frames shown per second of fields; LOW = the lowest
 * fps whose whole second started 2 s or more after the last change of setting */
static int fps, fps_low = 99, frame_fields = 1;
static long draw_us;        /* average time the warp took per frame in the last second */
static int fc_frames, fc_second, fc_lastfield, fc_lowfrom;
static long fc_us;

static long now_us(void)
{
    long secs, usecs;

    _TimeElapsed(&secs, &usecs);
    return secs * 1000000 + usecs;
}

static void fps_reset(void)
{
    int f = _VidSync(-1);

    fc_frames = 0;
    fc_us = 0;
    fc_second = f;
    fc_lastfield = f;
    fc_lowfrom = f + 2 * FIELDS_PER_SEC;
    fps_low = 99;
}

static void fps_count(long us)
{
    int f = _VidSync(-1), d;

    frame_fields = f - fc_lastfield;
    fc_lastfield = f;
    fc_frames++;
    fc_us += us;
    d = f - fc_second;
    if (d >= FIELDS_PER_SEC)
    {
        fps = (fc_frames * FIELDS_PER_SEC + d / 2) / d;
        draw_us = fc_us / fc_frames;
        if (fc_second >= fc_lowfrom && fps < fps_low)
            fps_low = fps;
        fc_frames = 0;
        fc_us = 0;
        fc_second = f;
    }
}

/* wait until the warp has stopped, and return the frame it has drawn */
static void *finish_frame(void)
{
    _MPEWait(mpe);
    CopyFromMPE(mpe, done, warps[cur].frame_done, sizeof(done));
    return (void *)done[0];
}

/* load warp n into the MPE and let it draw its first frame */
static void *start_warp(int n, long *us)
{
    long t;
    void *frame;

    cur = n;
    t = now_us();
    StartMPE(mpe, warps[n].code, (long)warps[n].code_size, warps[n].data, (long)warps[n].data_size);
    frame = finish_frame();
    *us = now_us() - t;
    return frame;
}

/* draw the next frame of the warp running now */
static void *next_frame(long *us)
{
    long t;
    void *frame;

    fields[0] = _VidSync(-1);
    CopyToMPE(mpe, warps[cur].fieldcount, fields, sizeof(fields));
    t = now_us();
    _MPERun(mpe, warps[cur].next);
    frame = finish_frame();
    *us = now_us() - t;
    return frame;
}

/* Fill a rectangle with direct DMA, in blocks of at most 8x8 */
static void fill_rect(void *frame, int x, int y, int w, int h, long color)
{
    int xx, yy, bw, bh;

    for (yy = y; yy < y + h; yy += 8)
    {
        bh = y + h - yy < 8 ? y + h - yy : 8;
        for (xx = x; xx < x + w; xx += 8)
        {
            bw = x + w - xx < 8 ? x + w - xx : 8;
            _DMABiLinear(SCREENFLAGS | DMA_DIRECT_BIT, frame, (bw << 16) | xx, (bh << 16) | yy, (void *)color);
        }
    }
}

static const char *chip_tag(void)
{
    if (chip_mode < 0)
        return "A2";
    return aries3_on ? "A3" : "A3C";
}

/* The panel, drawn into the finished frame before it is shown */
#define PANEL_X 20
#define PANEL_Y 14
#define PANEL_W 320
static void panel_draw(void *frame, int capped)
{
    char buf[64], lowbuf[8];

    if (fps_low == 99)
        strcpy(lowbuf, "--");
    else
        msprintf(lowbuf, "%2d", fps_low);
    fill_rect(frame, PANEL_X, PANEL_Y, PANEL_W, 52, CLR_BLACK);
    msprintf(buf, "WARP %d  FPS %2d LOW %s FLD %d %s", cur + 1, fps, lowbuf, frame_fields, chip_tag());
    DebugWS(SCREENFLAGS, frame, PANEL_X + 4, PANEL_Y + 3, CLR_YELLOW, buf);
    DebugWS(SCREENFLAGS, frame, PANEL_X + 4, PANEL_Y + 19, CLR_WHITE, warps[cur].title);
    msprintf(buf, "DRAW %6ld US  VSYNC %s", draw_us, capped ? "ON" : "OFF");
    DebugWS(SCREENFLAGS, frame, PANEL_X + 4, PANEL_Y + 35, CLR_WHITE, buf);
}

#ifdef TEST_AUTOPLAY
/* Scripted runs: each warp with vsync on, then off, 4 s each; log the readings of each
 * step, dump a frame 3 s in, then log "done" and stay on the last step */
#define STEP_FIELDS (4 * FIELDS_PER_SEC)
#define NUM_STEPS   (2 * NUM_WARPS)
static int script_step(int f, int start, int *want_warp, int *want_capped, int *dump_due)
{
    static int step = -1, dumped;
    int s = (f - start) / STEP_FIELDS;

    if (step >= NUM_STEPS)
        return 0;
    if (s != step)
    {
        if (step >= 0)
            test_log("warp %d vsync %s fps %d low %d fld %d draw_us %ld\n", step / 2 + 1,
                     step & 1 ? "off" : "on", fps, fps_low, frame_fields, draw_us);
        step = s;
        dumped = 0;
        if (step >= NUM_STEPS)
        {
            test_log("done\n");
            return 0;
        }
    }
    *want_warp = step / 2;
    *want_capped = !(step & 1);
    if (!dumped && f - start - step * STEP_FIELDS >= 3 * FIELDS_PER_SEC)
    {
        dumped = 1;
        *dump_due = 1;
    }
    return 1;
}
#endif

int main()
{
    char msg[256], name[32];
    long shown;             /* field in which the last frame was handed over */
    long us;
    void *frame;
    unsigned short b, last = 0;
    int n, capped = 1, panel = 1, dump_due = 0, want_capped;
#ifdef TEST_AUTOPLAY
    int start;
#endif

    chip_mode = _CompatibilityMode(0);
    test_log("boot chip %d\n", chip_mode);

    mpe = _MPEAlloc(MPE_ANY);
    if (mpe < 0)
        return 1;
    test_log("warp mpe %d\n", mpe);

    /* draw the first frame before changing the display */
    frame = start_warp(0, &us);
    _VidSetup(frame, SCREENFLAGS, SCREENWIDTH, SCREENHEIGHT, VID_VFILTER_NONE);
    _VidSync(1);
    shown = _VidSync(-1);
    fps_reset();
#ifdef TEST_AUTOPLAY
    start = _VidSync(-1);
#endif

    for (;;)
    {
        /* pad: controller 1, buttons on the press only */
        b = _Controller[1].buttons;
#ifdef TEST_AUTOPLAY
        b = 0;              /* Nuance reads the PC's controller even on a hidden desktop */
#endif
        n = cur;
        want_capped = capped;
        if (b & ~last & CTRLR_DPAD_RIGHT)
            n = (cur + 1) % NUM_WARPS;
        if (b & ~last & CTRLR_DPAD_LEFT)
            n = (cur + NUM_WARPS - 1) % NUM_WARPS;
        if (b & ~last & CTRLR_BUTTON_A)
            want_capped = !capped;
        if (b & ~last & CTRLR_BUTTON_B)
            panel = !panel;
        if ((b & ~last & CTRLR_BUTTON_C_UP) && chip_mode >= 0)
        {
            aries3_on = !aries3_on;
            _CompatibilityMode(aries3_on);
            fps_reset();
        }
        last = b;
#ifdef TEST_AUTOPLAY
        script_step(_VidSync(-1), start, &n, &want_capped, &dump_due);
#endif
        if (want_capped != capped)
        {
            capped = want_capped;
            fps_reset();
        }

        /* Three screen buffers: one on display, one waiting for the next field, and
         * one to draw in. */
        if (n != cur)
        {
            frame = start_warp(n, &us);
            fps_reset();
        }
        else
            frame = next_frame(&us);

        if (panel)
            panel_draw(frame, capped);
        if (dump_due)
        {
            msprintf(name, "warp%d_%s.raw", cur + 1, capped ? "on" : "off");
            test_dump(name, frame, SCREENWIDTH, SCREENHEIGHT);
            dump_due = 0;
        }

        /* The frame before this one must be on display first: until then the warp's
         * next buffer is still being shown. With vsync off, show every frame at once
         * (the picture may tear) so the frame rate isn't held to the fields. */
        if (capped)
            while (_VidSync(-1) == shown)
                ;
        _VidChangeBase(VID_CHANNEL_MAIN, SCREENFLAGS, frame);
        shown = _VidSync(-1);
        fps_count(us);

        _BiosPoll(msg);
    }
}
