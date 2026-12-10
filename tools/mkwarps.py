"""Make one warp from tutorial/ ready to link beside the other six.

Every warp uses the segment names warpc and warpd, and its copy of video.s exports
the same three symbols, so seven of them can't be linked into one program as they
are. This writes a copy of warpN.a with video.s pulled in and those names given the
warp's number:

    warpc, warpd      ->  warpNc, warpNd   (the linker makes warpNc_start, _size, ...)
    _warp_next        ->  _wN_next
    __fieldcount      ->  _wN_fieldcount
    _frame_done       ->  _wN_frame_done

Nothing else changes. The files in tutorial/ stay as they are.

usage: python mkwarps.py <tutorial/warpN.a> <out.a>
"""
import os
import re
import sys


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, out = sys.argv[1], sys.argv[2]
    n = re.search(r"warp(\d)\.a$", src, re.I).group(1)
    here = os.path.dirname(src)
    text = open(src, newline="").read()
    video = open(os.path.join(here, "video.s"), newline="").read()

    inc = re.compile(r'^[ \t]*\.include[ \t]+"video\.s".*$', re.M | re.I)
    if len(inc.findall(text)) != 1:
        sys.exit(f"{src}: expected one .include of video.s")
    text = inc.sub(lambda m: video, text)

    for old, new in ((r"\bwarpc\b", f"warp{n}c"), (r"\bwarpd\b", f"warp{n}d"),
                     (r"\b_warp_next\b", f"_w{n}_next"),
                     (r"\b__fieldcount\b", f"_w{n}_fieldcount"),
                     (r"\b_frame_done\b", f"_w{n}_frame_done")):
        text = re.sub(old, new, text)

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    header = f"; Made by tools/mkwarps.py from {src.replace(os.sep, '/')}: do not edit\r\n"
    open(out, "w", newline="").write(header + text)


if __name__ == "__main__":
    main()
