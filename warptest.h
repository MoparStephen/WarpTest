/*
 * WarpTest - shared definitions
 */

#ifndef WARPTEST_H
#define WARPTEST_H

/* testhooks.c: no-ops unless TEST_ options are built in */
void test_log(const char *fmt, ...);
void test_dump(const char *name, void *base, int w, int h);

#endif
