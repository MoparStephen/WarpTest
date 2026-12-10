# WarpTest: Jeff Minter's LLAMA warp tutorial, all seven stages in one NUON program
#
# gmake              - warptest.cof, cd_app.cof, NUON.CD
# Test builds (gmake clean first): gmake TEST="-DTEST_LOG -DTEST_AUTOPLAY -DTEST_DUMP"
#   (see testhooks.c)
# Needs %VMLABS% set, %VMLABS%\bin on the path, and python (tools/mkwarps.py).

VMLABS ?= C:/Development/vmlabs
export VMLABS
include $(VMLABS)/util/nuon_build_tools.mk

TEST =
CFLAGS = -O2 -Wall $(TEST)

# -r19: whole numbers in addr instructions are whole pixels, as in the tutorial's own
# batch files. Without it the picture is garbage.
WARPAS = llama -fcoff -nologo -c -r19 -Itutorial

WARPOBJ = gen/warp1.o gen/warp2.o gen/warp3.o gen/warp4.o gen/warp5.o gen/warp6.o gen/warp7.o
OBJ = main.o testhooks.o $(WARPOBJ)

NUON.CD: cd_app.cof
	CreateNuonCD

cd_app.cof: warptest.cof
	coffpack -o cd_app.cof warptest.cof

warptest.cof: $(OBJ)
	$(CC) -o warptest.cof $(OBJ) -lmutil

main.o testhooks.o: warptest.h

.SECONDARY:

gen/warp%.a: tutorial/warp%.a tutorial/video.s tools/mkwarps.py
	python tools/mkwarps.py tutorial/warp$*.a gen/warp$*.a

gen/warp%.o: gen/warp%.a tutorial/MERLIN.I tutorial/SCRNDEFS.I tutorial/llama.hex
	$(WARPAS) -o gen/warp$*.o gen/warp$*.a

clean:
	-$(RM) *.o
	-$(RM) *.cof
	-$(RM) NUON.CD
	-$(RM) gen\*.o
	-$(RM) gen\*.a
