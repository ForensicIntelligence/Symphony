"""Generate cycle-counted NMOS 6502 speaker code for the 51-cycle PWM player."""

from functools import cache
from pathlib import Path

from pwm_keys import KEY_POLL, KEY_TAIL

PERIOD = 51


# Two high times per PCM sample, spaced as evenly as 6502 timing permits.
# Each high pulse includes its four-cycle $C030 read. Seven cycles at the
# end of the second carrier cell cover the final JMP and the next $C030 read.
WIDTH_PAIRS = (
    (4, 4), (6, 6), (7, 8), (9, 9), (11, 10),
    (12, 13), (14, 14), (15, 16), (17, 18), (19, 19),
    (20, 21), (22, 23), (24, 24), (26, 25), (27, 28),
    (29, 29), (31, 30), (33, 32), (34, 34), (36, 35),
    (38, 37), (39, 39), (40, 41), (43, 42), (44, 44),
)

# X counts bytes backward through a stream page. Y selects a dictionary
# word. The zero low byte of each pointer makes every indexed read constant
# time. Each kernel patches its own absolute JMP before leaving.
NEXT_SAMPLE = (
    KEY_POLL,
    (5, "lda (pwm_book),y"), (4, "sta @next+1"), (5, "inc pwm_book+1"),
    (5, "lda (pwm_book),y"), (4, "sta @next+2"), (5, "inc pwm_book+1"),
)

NEXT_WORD = (
    (2, "dex"), (2, "cpx #$ff"), (3, "lda pwm_cursor+1"), (2, "adc #0"),
    (2, "tay"), (4, "lda pwm_page_map,y"), (3, "sta pwm_cursor+1"),
    # The page changes every 256 codewords. Its second bit flips the
    # visible text page about five times per second, with no timing jitter.
    (2, "lsr a"), (2, "and #1"), (2, "tay"), (4, "lda $c054,y"),
    (2, "txa"), (2, "tay"), (5, "lda (pwm_cursor),y"), (2, "tay"),
    (2, "lda #>pwm_low_1"), (3, "sta pwm_book+1"),
    (4, "lda pwm_low_0,y"), (4, "sta @next+1"),
    (4, "lda pwm_high_0,y"), (4, "sta @next+2"),
)


def padding(cycles):
    """Keep A, X, Y and carry live while consuming an exact interval."""
    if cycles >= 12 and cycles != 13:
        return [f"jsr pwm_idle_{cycles}"]
    if cycles >= 7 and cycles % 2:
        return ["php", "plp"] + ["nop"] * ((cycles - 7) // 2)
    if cycles % 2:
        return ["bit $08"] + ["nop"] * ((cycles - 3) // 2)
    return ["nop"] * (cycles // 2)


def schedule(operations, widths):
    """Fit ordered instructions into the four intervals between toggle reads."""
    high1, high2 = widths
    available = (high1 - 4, PERIOD - high1 - 4, high2 - 4, PERIOD - high2 - 4 - 3)

    @cache
    def fill(interval, start):
        if interval == len(available):
            return [] if start == len(operations) else None
        remaining = available[interval]
        choices = []
        for end in range(start, len(operations) + 1):
            if end > start:
                remaining -= operations[end - 1][0]
            if remaining < 0:
                break
            if remaining != 1:              # no single-cycle 6502 instruction
                choices.append((end, remaining))
        for end, remaining in reversed(choices):
            following = fill(interval + 1, end)
            if following is not None:
                actions = [op for _, op in operations[start:end]] + padding(remaining)
                return ["bit $c030", *actions, *following]
        return None

    result = fill(0, 0)
    if result is None:
        raise ValueError(f"No PWM instruction schedule for widths {widths}")
    return result


def write_kernels(work: Path):
    """Generate speaker routines and reserve their runtime dispatch planes."""
    lines = """
pwm_cursor = $06
pwm_book = $0c
pwm_start:
    lda #0
    sta pwm_cursor
    sta pwm_book
    lda #>pwm_low_1
    sta pwm_book+1
    lda #>pwm_stream
    sta pwm_cursor+1
    ldx #$ff
    txa
    tay
    lda (pwm_cursor),y
    tay
    lda pwm_low_0,y
    sta @first+1
    lda pwm_high_0,y
    sta @first+2
@first: jmp $ffff
""".strip().splitlines()

    for bank, operations in (("sample", NEXT_SAMPLE), ("word", NEXT_WORD)):
        for level, pair in enumerate(WIDTH_PAIRS):
            lines.append(f"pwm_{bank}_{level}:")
            if bank == "word" and level == 12:
                assert pair == (24, 24)
                lines.append("    limited_quiet_word")
                continue
            lines.extend("    " + op for op in schedule(operations, pair))
            lines.append("@next: jmp $ffff")
            if bank == "sample":
                lines.extend(KEY_TAIL)

    # Adjacent entry points share NOPs. JSR + RTS costs twelve cycles.
    # The odd-cycle chain ends with a three-cycle BIT before the return.
    for longest, shortest in ((44, 12), (43, 15)):
        for cycles in range(longest, shortest, -2):
            lines.append(f"pwm_idle_{cycles}: nop")
        lines.append(f"pwm_idle_{shortest}:")
        if shortest == 15:
            lines.append("    bit $08")
        lines.append("    rts")

    lines.append("pwm_gate_addresses:")
    for bank in ("sample", "word"):
        for prefix in ("<", ">"):
            addresses = [f"{prefix}pwm_{bank}_{level}" for level in range(len(WIDTH_PAIRS))]
            lines.append("    .byte " + ", ".join(addresses))
    lines += [
        "pwm_palettes:", '.incbin "voice-palettes.bin"',
        ".res (-*) & $ff, 0", "pwm_page_map:",
        "pwm_end_page: .byte >(pwm_page_map + (9 + STREAM_PAGES) * 256)",
        "    repeat_controls", "pwm_first_mapped_page = * - pwm_page_map",
        '.assert pwm_first_mapped_page <= >(pwm_page_map + 9 * 256), error, "controls overlap stream map"',
        ".repeat $c1 - pwm_first_mapped_page, i", "    p .set i + pwm_first_mapped_page",
        "    .if p = >(pwm_page_map + (9 + STREAM_PAGES) * 256)",
        "        .byte >(pwm_page_map + 9 * 256)", "    .else", "        .byte p",
        "    .endif", ".endrepeat",
        '    .include "keys.s"', ".res pwm_page_map + 256 - *, 0",
        "pwm_low_0:", "pwm_high_0 = pwm_low_0+$100", "pwm_low_1 = pwm_low_0+$200",
        '.incbin "voice-pairs.bin"',
        "pwm_stream:", '.assert pwm_stream = pwm_page_map + 9*256, error, "table size"',
        '.incbin "stream.bin"', '.assert * - pwm_stream = STREAM_PAGES*256, error, "stream size"',
        '.assert * <= $c000, error, "player exceeds 48K"',
    ]
    (work / "pwm_kernels.inc").write_text("\n".join(lines) + "\n")
