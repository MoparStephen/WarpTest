; video.s - hands finished frames to the MPE that runs the BIOS
;
; Replaces the video.s of the original tutorial, which programmed the video
; hardware itself. On Aries only the BIOS may do that, and only MPE 3 may call
; the BIOS, so the warp runs on an MPE of its own and main.c shows its frames.
;
; The warp code still calls the same two routines:
;
;   SetUpVideo   nothing left to do; main.c sets up the display
;   SetVidBase   r0 = address of the frame just drawn. Leaves it in
;                _frame_done and stops this MPE. main.c waits for that, shows
;                the frame, and starts this MPE again at _warp_next.

; main.c also keeps __fieldcount up to date, as the video interrupt used to.

    .export _warp_next
    .export __fieldcount
    .export _frame_done

    .segment    warpd
    .align.v

; main.c copies whole vectors, so each of these has one to itself

__fieldcount:                       ;count of fields

    .dc.s   0,0,0,0

_frame_done:                        ;address of the last finished frame

    .dc.s   0,0,0,0

    .segment    warpc

SetUpVideo:

    rts t,nop

SetVidBase:

    nop                             ;r0 is loaded in the jsr's delay slot
    st_s    r0,_frame_done

; the frame must be complete in memory before it is shown

    jsr dma_finished,nop
    halt
    nop
    nop

; the frame loop keeps everything it needs in data RAM, so only the stack
; pointer has to be set again

_warp_next:

    st_s    #(local_ram_base+4096),sp
    jmp frame_loop,nop
