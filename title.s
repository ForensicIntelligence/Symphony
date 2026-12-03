; 40-column double-buffered title. Included in the player, after the loader
; has finished executing at $0800. Visible text cells alone are written.
.proc draw_title
        page1 = $06
        page2 = $08
        row_number = $0a
        source = $0b

        lda #$df
        ldx $fbb3               ; Apple II Technical Note #7: $06 on the IIe
        cpx #$06
        bne set_case
        sta $c000               ; 80STORE off, page 2 comes from main memory
        sta $c00c               ; 40 columns
        sta $c00e               ; primary character set
        lda #$ff
set_case:
        sta case_mask+1
        bit $c051
        bit $c054
        ldx #23
row:
        stx row_number
        lda row_lo,x
        sta page1
        sta page2
        lda row_hi,x
        sta page1+1
        clc
        adc #4
        sta page2+1
        ldy #39
cell:
        cpx #0
        beq edge
        cpx #23
        beq edge
        cpy #0
        beq edge
        cpy #39
        beq edge
        lda #$a0
        sta (page1),y
        bne second
edge:
        tya
        eor row_number
        lsr
        lda #$20                ; inverse space is a solid block on both models
        bcc first
        lda #$a0
first:  sta (page1),y
        eor #$80                ; page 2 advances the border by one text cell
second: sta (page2),y
        dey
        bpl cell
        dex
        bpl row

        lda #<lines
        sta source
        lda #>lines
        sta source+1
        jsr line
        ldx $0c03
        lda info_low,x
        sta source
        lda info_high,x
        sta source+1
        jsr line                ; text printing preserves the selection in X
        lda title_low,x
        sta source
        lda title_high,x
        sta source+1
line:
        ldy #0
        lda (source),y
        beq done
        sta page1+1
        clc
        adc #4
        sta page2+1
        iny
        lda (source),y
        sta page1
        sta page2
        iny
glyph:
        lda (source),y
        beq next_line
        cmp #'#'                ; solid pixels in the beamed notes
        beq block
        cmp #'a'
        bcc normal
case_mask:
        and #$ff                ; patched to $df for uppercase-only Apple II/II+
normal: ora #$80
        bne print
block:  lda #$20
print:  sta (page1),y
        sta (page2),y
        iny
        bne glyph
next_line:
        iny
        tya
        clc
        adc source
        sta source
        bcc line
        inc source+1
        bne line
done:   rts

        .define row_address(r) ($0400 + (((r) & 7) * $80) + (((r) / 8) * 40))
row_lo: .repeat 24, r
        .byte <row_address(r)
        .endrepeat
row_hi: .repeat 24, r
        .byte >row_address(r)
        .endrepeat

        ; Y is two on the first character, immediately after its address.
        .macro text_at r, col, phrase
        .local base, first_column
        first_column = row_address(r)
        base = first_column + col - 2
        .assert col >= 1 .and col + .strlen(phrase) <= 39, error, "text reaches border"
        .byte >base, <base, phrase, 0
        .endmacro
        .macro centered r, phrase
        text_at r, ((40 - .strlen(phrase)) / 2), phrase
        .endmacro

lines:
        centered 2, "Forensic Intelligence, Ltd."
        centered 3, "presents"
        text_at 5, 6, "####                     ####"
        text_at 6, 6, "#  #                     #  #"
        text_at 7, 6, "#  #      Symphony       #  #"
        text_at 8, 5, "## ##                    ## ##"
        centered 10, "four-part polyphony on a"
        centered 11, "bone-stock Apple //e."
        centered 14, "Left / Right arrows change song"
        centered 21, "www.forensicintelligence.ca/symphony/"
        .byte 0
info_low:   .lobytes music_info, music_info, music_info, speech_info
info_high:  .hibytes music_info, music_info, music_info, speech_info
music_info:
        text_at 16, 2, "Our OS sums four MOD voices on this"
        text_at 17, 2, "Apple to build a dictionary of mono"
        text_at 18, 2, "waveforms. The 6502 plays them with"
        text_at 19, 2, "variable-width pulses at $C030."
        .byte 0
speech_info:
        text_at 16, 2, "The original Winamp 1.91 demo."
        text_at 17, 2, "JJ McKay, recorded for Nullsoft."
        text_at 18, 2, "One voice uses the same Apple mixer."
        text_at 19, 1, "Three plays, then silence. Use arrows."
        .byte 0
title_low:  .lobytes copper, night, velvet, signature
title_high: .hibytes copper, night, velvet, signature
copper:    centered 13, "Copper Kite"
           .byte 0
night:     centered 13, "Night Signal"
           .byte 0
velvet:    centered 13, "Velvet Rain"
           .byte 0
signature: centered 13, "Winamp Really Whips"
           .byte 0
.endproc
