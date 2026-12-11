"""Builds tools/warp_explorer.html from warp_explorer.src.html: puts warp7's llama tile
(tutorial/llama.hex, read by warp_model.llama_tile) in place of LLAMA_DATA."""
import os

from warp_model import llama_tile

HERE = os.path.dirname(os.path.abspath(__file__))
data = ",".join("0x%08x" % int(v) for v in llama_tile().ravel())
src = open(os.path.join(HERE, "warp_explorer.src.html"), encoding="utf-8").read()
assert "LLAMA_DATA" in src
out = src.replace("LLAMA_DATA", data)
with open(os.path.join(HERE, "warp_explorer.html"), "w", encoding="utf-8", newline="\n") as f:
    f.write(out)
print("wrote warp_explorer.html,", len(out), "bytes")
