/*
 * testhooks.c - for running WarpTest headless in an emulator. Everything here compiles
 * away unless one of these is defined (gmake TEST="..."):
 *   TEST_LOG       - write warptest_log.txt (beside the .cof in Nuance)
 *   TEST_AUTOPLAY  - ignore the pad and run each warp with vsync on, then off, 4 s each,
 *                    logging one line per step, then "done" (see main.c)
 *   TEST_DUMP      - with TEST_AUTOPLAY and TEST_LOG: dump a frame 3 s into each step as
 *                    warpN_on.raw / warpN_off.raw (32-bit YCrCb, 360x240)
 */

#include <nuon/bios.h>
#include "warptest.h"

#ifdef TEST_LOG
#include <stdarg.h>
#include <stdio.h>
#include <fcntl.h>
static int logfd = -1;
#endif

void test_log(const char *fmt, ...)
{
#ifdef TEST_LOG
    char line[256];
    int err, n;
    va_list ap;

    if (logfd < 0)
    {
        logfd = _FileOpen("warptest_log.txt", O_WRONLY | O_CREAT | O_TRUNC, 0666, &err);
        if (logfd < 0)
            return;
    }
    va_start(ap, fmt);
    n = vsprintf(line, fmt, ap);
    va_end(ap);
    _FileWrite(logfd, line, n, &err);
#else
    (void)fmt;
#endif
}

void test_dump(const char *name, void *base, int w, int h)
{
#if defined(TEST_DUMP) && defined(TEST_LOG)
    int err, fd;

    fd = _FileOpen(name, O_WRONLY | O_CREAT | O_TRUNC, 0666, &err);
    if (fd >= 0)
    {
        _FileWrite(fd, (char *)base, w * h * 4, &err);
        _FileClose(fd, &err);
        test_log("dumped %s %dx%d\n", name, w, h);
    }
#else
    (void)name;
    (void)base;
    (void)w;
    (void)h;
#endif
}
