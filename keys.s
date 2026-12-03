; Discard any keystroke that arrived during a disk seek or the waveform mix.
; Run once immediately before the first note of the newly loaded song.
.proc pwm_flush_key
        bit $c000
        bpl done
        bit $c010
done:   rts
.endproc

; Called only by a PWM gate that saw the high bit set in the keyboard latch.
.proc pwm_handle_key
        php
        pha
        lda $c000
        bit $c010               ; acknowledge exactly one pending keystroke
        cmp #$88                ; left arrow (also Ctrl-H)
        beq left
        cmp #$95                ; right arrow (also Ctrl-U)
        beq right
        pla                     ; the interrupted gate can resume in place
        plp
        rts

left:   ldy $0c03               ; current index in the resident disk reader
        ldx previous_song,y
        bpl selected
right:  ldy $0c03
        ldx next_song,y
selected:
        pla                     ; discard saved A, flags and gate return PC
        plp
        pla
        pla
        txa
        jmp $0c00               ; resident loader takes the absolute index in A

previous_song:  .byte 3, 0, 1, 2
next_song:      .byte 1, 2, 3, 0
.endproc
