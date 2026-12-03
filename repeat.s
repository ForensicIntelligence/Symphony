; The bonus ends with a silent codeword. Its last sample uses level 12,
; a pair of 24-cycle highs. Only this word gate needs to count stream wraps.
; A page greater than any RAM page disables the count for ordinary music.
pwm_limit_page = $0e
pwm_negative_passes = $0f

.macro limited_quiet_word
        .local finish_branch, finish_target, next_gate
        bit $c030              ; first leading edge
        dex
        cpx #$ff
        lda pwm_cursor+1
        adc #0
        tay                    ; requested page, before the wrap lookup
        cpy pwm_limit_page     ; carry only on a completed bonus pass
        lda pwm_negative_passes
        bit $08
        bit $c030              ; falling edge at cycle 24
        adc #0
        sta pwm_negative_passes
finish_branch:
        beq finish_target
        lda pwm_page_map,y
        sta pwm_cursor+1
        lsr a
        and #1
        tay
        bit $08
        bit $c030              ; second leading edge at cycle 51
        lda $c054,y
        txa
        tay
        lda (pwm_cursor),y
        tay
        lda #>pwm_low_1
        sta pwm_book+1
        bit $c030              ; final falling edge at cycle 75
        lda pwm_low_0,y
        sta next_gate+1
        lda pwm_high_0,y
        sta next_gate+2
        nop
        nop
next_gate:
        jmp $ffff

finish_target:
        ; The taken branch has already consumed three cycles (four if
        ; crossing a page). Complete the same final pulse at cycles 51/75.
        .if >(finish_branch + 2) = >finish_target
                jsr pwm_idle_15
        .else
                jsr pwm_idle_14
        .endif
        bit $c030
        jsr pwm_idle_20
        bit $c030
        jmp pwm_wait_for_arrow
.endmacro

; Stream page numbers occupy only part of the 256-byte translation table.
; Its unused low entries hold this startup code and keyboard-only wait.
; The key handler fits after the highest possible page index ($c0).
.macro repeat_controls
pwm_set_limit:
        lda #$fd               ; -3, -2, -1, then 0 ends the third play
        sta pwm_negative_passes
        ldx $0c03
        cpx #3
        bne unlimited
        lda pwm_end_page
        bne set_limit
unlimited:
        lda #$ff
set_limit:
        sta pwm_limit_page
        rts

pwm_wait_for_arrow:
        bit $c000
        bpl pwm_wait_for_arrow
        jsr pwm_handle_key     ; arrows tail-call the resident disk loader
        jmp pwm_wait_for_arrow
.endmacro
