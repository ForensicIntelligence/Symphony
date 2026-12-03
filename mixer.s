; Resident startup mixer. Each song supplies four independent 4-bit voice
; values for every entry in its four-sample dictionary. Expand the 1,024
; mixed amplitudes into the gate addresses used by the timed player.
        .res $0e00 - *, 0

.proc mix_voices
        ; Caller passes three little-endian pointers. Leave them intact.
        stem_base = $10         ; eight page-aligned stem pages
        palettes  = $12         ; 16 signed byte values per voice
        gates     = $14         ; 25 lows, 25 highs, repeat for word gates

        first     = $16         ; voices 0/1, becomes low address plane
        second    = $18         ; voices 2/3, becomes high address plane
        packed    = $1a
        total     = $1b
        low_byte  = $1c
        high_byte = $1d
        phase     = $1e
        gate_bank = $1f

        cld
        lda stem_base
        sta first
        sta second
        lda stem_base+1
        sta first+1
        clc
        adc #1
        sta second+1
        lda #0
        sta phase
        sta gate_bank

; A contains two voice indices. Add their signed palette levels. The
; contract keeps the signed total in range. Ignore carries between adds
; so two's-complement negatives are added just like positive bytes.
        .macro mix_pair palette_offset
        sta packed
        lsr a
        lsr a
        lsr a
        lsr a
        .if palette_offset
                ora #palette_offset
        .endif
        tay
        lda (palettes),y
        .if palette_offset
                clc
                adc total
        .endif
        sta total
        lda packed
        and #$0f
        ora #(palette_offset + 16)
        tay
        lda (palettes),y
        clc
        adc total
        .endmacro

start_phase:
        ldx #0
entry:
        txa
        tay
        lda (first),y
        mix_pair 0
        sta total
        txa
        tay
        lda (second),y
        mix_pair 32

        tay
        lda mix_levels,y       ; index signed sum as its 8-bit pattern
        clc
        adc gate_bank
        tay
        lda (gates),y
        sta low_byte
        tya
        clc
        adc #25
        tay
        lda (gates),y
        sta high_byte

        txa
        tay
        lda low_byte
        sta (first),y
        lda high_byte
        sta (second),y
        inx
        bne entry

        inc phase
        lda phase
        cmp #4
        beq done
        cmp #3
        bne next_pair
        lda #50                ; fourth sample fetches the next stream word
        sta gate_bank
next_pair:
        inc first+1
        inc first+1
        inc second+1
        inc second+1
        jmp start_phase
done:
        rts
.endproc

        .assert mix_voices = $0e00, error, "mixer ABI moved"
        .res $0f00 - *, 0
mix_levels:
        .incbin "mix-levels.bin"
        .assert * - mix_levels = 256, error, "expected one level per signed sum"
