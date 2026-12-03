; Symphony / Copper Kite. 48 KiB Apple II, Disk II in any bootable slot.
; Playback uses only NMOS 6502 instructions and the built-in speaker.
        .setcpu "6502"
        .org $1000
        .include "sound.inc"

start:
        sei
        cld
        ; Mix four stored MOD voice contributions for each dictionary entry.
        ; The resident OS replaces the packed input with speaker addresses.
        lda #<pwm_low_0
        sta $10
        lda #>pwm_low_0
        sta $11
        lda #<pwm_palettes
        sta $12
        lda #>pwm_palettes
        sta $13
        lda #<pwm_gate_addresses
        sta $14
        lda #>pwm_gate_addresses
        sta $15
        jsr $0e00
        jsr draw_title
        jsr pwm_flush_key
        jsr pwm_set_limit
        jmp pwm_start

        .include "repeat.s"
        .include "title.s"
        .include "pwm_kernels.inc"
