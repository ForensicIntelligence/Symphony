; The Disk II ROM loads track 0, sector 0 at $0800 and jumps to $0801.
; Load the four-page resident disk driver at $0c00 using the same ROM.
        .setcpu "6502"
        .org $0800

resident_cold  = $0c04
data_hi        = $27
slot_x16       = $2b
sector         = $3d

boot_sector:
        .byte 1
        lda data_hi
        cmp #$09                ; first return is the read of $0800
        bne loaded
        sei
        cld
        txa                     ; slot*16 from BOOT0
        lsr a
        lsr a
        lsr a
        lsr a
        ora #$c0
        sta read_sector+2       ; reader is at $Cn5C in the boot slot

        bit $c051
        bit $c054
        ldx #119
        lda #$a0
clear:
        .repeat 8, block
        sta $0400 + 128 * block,x
        .endrepeat
        dex
        bpl clear
        ldx #message_end - message - 1
show:
        lda message,x
        ora #$80
        sta $05a8 + (40 - (message_end - message)) / 2,x
        dex
        bpl show

        lda #$0c
        sta data_hi
loaded:
        cmp #$10
        beq launch
        ; $0c,$0d,$0e,$0f pages come from address-field IDs 2,4,6,8.
        and #3
        asl a
        clc
        adc #2
        sta sector
        ldx slot_x16
read_sector:
        jmp $c05c
launch:
        ldx slot_x16
        jmp resident_cold

message:
        .byte "LOADING MUSIC..."
message_end:
        .res 256 - (* - boot_sector), 0
