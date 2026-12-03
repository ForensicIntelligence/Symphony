; Resident four-selection Disk II reader for a 48K Apple II. The boot sector
; loads this from track zero into RAM above both text pages. The music
; program may overwrite every byte from $1000 to $bfff.
        .setcpu "6502"
        .org $0c00

data_ptr       = $26            ; BOOT0's sector destination
slot_x16       = $2b            ; other BOOT0 inputs
sector         = $3d
wanted_track   = $41
wait           = $fca8          ; ROM delay, preserves X and Y
player         = $1000

resident:
        jmp select_song         ; $0C00: A = absolute song index, never returns
current_song:
        .byte 0                 ; $0C03: readable throughout playback
cold:
        stx boot_slot           ; $0C04: X = slot*16, head is on T0/phase 0
        stx stepper_index
        txa
        lsr a
        lsr a
        lsr a
        lsr a
        ora #$c0
        sta read_sector+2
        lda #0
        sta head_track

select_song:
        sei
        cld
        ldx #$ff                ; drop any player return address before reload
        txs
        cmp #4
        bcc select_valid
        lda #0
select_valid:
        sta current_song
        ; The title animates via text page 2. The ROM's read-complete jump
        ; always lands at $0801, so reinstall this four-byte trampoline.
        bit $c051
        bit $c054
        ldx #3
restore_callback:
        lda callback,x
        sta $0800,x
        dex
        bpl restore_callback
        jsr loading_screen

        ldx boot_slot
        stx slot_x16
        lda $c08e,x             ; read mode, drive 1, motor on
        lda $c08c,x
        lda $c08a,x
        lda $c089,x
        ldx stepper_index       ; re-engage last phase before moving
        lda $c081,x
        lda #$48
        jsr wait
        lda #>player
        sta data_ptr+1
        lda #0
        sta data_ptr
        ; Region zero is the common program. BOOT0 advances data_ptr by
        ; one page after every read. Keep that pointer when selecting the
        ; private region so the two spans form one contiguous RAM image.
begin_region:
        tax
        stx current_region
        lda region_tracks,x
        sta goal_track
        lda region_pages,x
        sta pages_left

seek:
        lda head_track
        cmp goal_track
        beq on_track
        bcc higher
        lda #6                  ; previous phase (subtract two modulo eight)
        jsr move_track
        dec head_track
        jmp seek
higher:
        lda #2
        jsr move_track
        inc head_track
        jmp seek

on_track:
        ldx current_region
        ldy region_indices,x
prepare_track:
        lda head_track
        sta wanted_track
        asl a
        clc
        adc head_track          ; three address-field IDs of skew per track
        sta skew
request:
        sty order_index
        lda sector_order,y
        clc
        adc skew
        and #15
        sta sector
        ldx slot_x16
read_sector:
        jmp $c05c               ; ROM checks T/S and checksum, advances data_ptr

loaded_sector:
        dec pages_left
        beq end_region
        ldy order_index
        iny
        cpy #16
        bcc request
        lda #2
        jsr move_track
        inc head_track
        ldy #0
        jmp prepare_track

end_region:
        lda current_region
        bne start_music
        lda current_song
        clc
        adc #1                 ; selected body follows shared region 0
        jmp begin_region
start_music:
        ldx stepper_index
        lda $c080,x             ; remember phase and track, release the coil
        ldx slot_x16
        lda $c088,x             ; motor off before the first note
        jmp player

; Move one full track in either direction. The first half-step returns to
; this routine and falls through into the second. $48 gives about 13.7 ms
; of settling per half-step; a subsequent ROM read waits for spindle lock.
move_track:
        sta stride+1
        jsr half_step
half_step:
        ldx stepper_index
        lda $c080,x
        txa
        clc
stride: adc #2
        and #6
        ora boot_slot
        tax
        stx stepper_index
        lda $c081,x
        lda #$48
        jmp wait

loading_screen:
        ldx #119                ; clear visible cells, preserve screen holes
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
        lda current_song
        clc
        adc #$b1
        sta $05a8 + (40 - (message_end - message)) / 2 + 13
        rts

message:
        .byte "LOADING SONG 1 OF 4..."
message_end:
callback:
        .byte 1                 ; BOOT0 reads one sector and relinquishes control
        jmp loaded_sector
sector_order:
        .byte 0,2,4,6,8,10,12,14,1,3,5,7,9,11,13,15
; Generated from the packed disk layout. Each list has five entries,
; first the common prefix, then one body for each of the four selections.
        .include "layout.inc"

boot_slot:      .byte 0
head_track:     .byte 0
stepper_index:  .byte 0
goal_track:     .byte 0
current_region: .byte 0
pages_left:     .byte 0
order_index:    .byte 0
skew:           .byte 0

        .assert resident = $0c00 .and current_song = $0c03 .and cold = $0c04, error, "resident ABI moved"
        .include "mixer.s"
        .res 1024 - (* - resident), 0
