"""Regenerate the original Night Signal and Velvet Rain ProTracker modules."""

import math
from pathlib import Path
import random
import struct

from music_score import note_event, pcm


MUSIC = Path(__file__).resolve().parents[1] / "music"
PHASE = math.tau / 32
DRUM_RATE = 3546895 / 428  # samples per second when played at C-2
CUT = bytes((0, 0, 0x0C, 0))


def module(title, samples, rows):
    data = bytearray(title.encode("ascii").ljust(20, b"\0"))
    for name, waveform, volume in samples + [("", b"", 0)] * (31 - len(samples)):
        data.extend(struct.pack(">22sHBBHH", name.encode(), len(waveform) // 2,
                                0, volume, 0, 1))
    data.extend(bytes((2, 0, 0, 1)) + bytes(126) + b"M.K.")
    data.extend(b"".join(event for row in rows for event in row))
    data.extend(b"".join(waveform for _, waveform, _ in samples))
    return bytes(data)


def blank_score():
    return [[bytes(4) for _ in range(4)] for _ in range(128)]


def phrase(rows, bar, lane, instrument, notes):
    for offset, note in notes:
        rows[bar * 16 + offset][lane] = note_event(note, instrument)


def night_signal():
    sin, exp = math.sin, math.exp
    rng = random.Random(781)
    # An odd-harmonic pulse, a short phase-modulated plink, and a filtered buzz.
    lead = pcm(8704, lambda i: (1 - exp(-i / 12)) * exp(-i / 4700)
               * (0.75 * sin(i * PHASE) + 0.22 * sin(3 * i * PHASE)
                  + 0.12 * sin(5 * i * PHASE)))
    arp = pcm(2560, lambda i: (1 - exp(-i / 8)) * exp(-i / 650)
              * sin(i * PHASE + 1.8 * exp(-i / 440) * sin(2 * i * PHASE)))
    bass = pcm(3456, lambda i: (1 - exp(-i / 13)) * exp(-i / 1420)
               * (0.77 * sin(i * PHASE) + 0.3 * sin(2 * i * PHASE)
                  + 0.18 * exp(-i / 770) * sin(4 * i * PHASE)))
    kick = pcm(1856, lambda i: (1 - exp(-i / 5)) * exp(-i / 430)
               * sin(math.tau * (97 * i / DRUM_RATE + 4.5 * (1 - exp(-i / 109)))))
    clap = pcm(1536, lambda i: (1 - exp(-i / 4)) * exp(-i / 230)
               * (0.7 * rng.uniform(-1, 1) * (0.74 + 0.26 * sin(i / 20))
                  + 0.42 * sin(i * 0.224)))
    hat = pcm(640, lambda i: (1 - exp(-i / 3)) * exp(-i / 114)
              * (0.5 * sin(i * 1.76 + 1.9 * sin(i * 1.33)) + 0.42 * rng.uniform(-1, 1)))
    kit = [("Pulse beacon", lead, 52), ("Sequence plink", arp, 34),
           ("Motor bass", bass, 57), ("Kick", kick, 57),
           ("Electronic clap", clap, 54), ("Closed hat", hat, 33)]
    melody = [
        [(1, "E2"), (3, "E2"), (6, "B2"), (9, "A2"), (12, "G2")],
        [(1, "E2"), (3, "E2"), (6, "D3"), (10, "B2"), (14, "G2")],
        [(1, "E2"), (3, "G2"), (6, "C3"), (9, "B2"), (12, "G2")],
        [(0, "F#2"), (4, "A2"), (7, "D3"), (12, "F#3"), (14, "D3")],
        [(1, "E2"), (3, "E2"), (6, "B2"), (9, "A2"), (12, "G2")],
        [(1, "G2"), (3, "B2"), (6, "D3"), (10, "G3"), (14, "D3")],
        [(1, "A2"), (3, "A2"), (6, "E3"), (9, "D3"), (12, "C3")],
        [(0, "B2"), (4, "F#2"), (7, "D#2"), (10, "B1"), (12, "E2")],
    ]
    chords = [("E2", "G2", "B2"), ("E2", "B2", "D3"), ("C2", "E2", "G2"),
              ("D2", "F#2", "A2"), ("E2", "G2", "B2"), ("G2", "B2", "D3"),
              ("A2", "C3", "E3"), ("B1", "D#2", "F#2")]
    roots = [("E1", "B1", "E2"), ("E1", "B1", "D2"), ("C1", "G1", "C2"),
             ("D1", "A1", "D2"), ("E1", "B1", "E2"), ("G1", "D2", "G2"),
             ("A1", "E2", "A2"), ("B1", "F#1", "B2")]
    rows = blank_score()
    for bar, notes in enumerate(melody):
        phrase(rows, bar, 0, 1, notes)
        root, third, fifth = chords[bar]
        phrase(rows, bar, 1, 2, zip((0, 2, 4, 6, 8, 10, 12, 14),
                                    (root, fifth, third, fifth, root, third, fifth, third)))
        root, fifth, octave = roots[bar]
        phrase(rows, bar, 2, 3, zip((0, 3, 6, 8, 11, 14),
                                    (root, root, fifth, root, octave, fifth)))
        for step, drum in ((0, 4), (2, 6), (4, 5), (6, 6), (8, 4), (10, 6),
                           (12, 5), (14, 6)):
            rows[bar * 16 + step][3] = note_event("C2", drum)
        if bar in (1, 3, 6):
            rows[bar * 16 + 15][3] = note_event("C2", 5, 28)
    rows[124][1:4] = [note_event("E2", 2), note_event("E1", 3), note_event("C2", 4)]
    rows[126] = [CUT] * 4
    return module("Night Signal", kit, rows)


def velvet_rain():
    sin, exp = math.sin, math.exp
    rng = random.Random(1214)
    # Delayed vibrato on the horn; the quiet piano tine blooms as its strike fades.
    def horn_wave(i):
        phase = i * PHASE + 0.31 * (1 - exp(-i / 2200)) * sin(i * 0.0038)
        return ((1 - exp(-i / 205)) * exp(-i / 10800)
                * (0.74 * sin(phase) + 0.33 * sin(2 * phase) + 0.16 * sin(3 * phase)))

    horn = pcm(18432, horn_wave)
    keys = pcm(8960, lambda i: (1 - exp(-i / 15)) * exp(-i / 2310)
               * sin(i * PHASE + 1.24 * exp(-i / 490) * sin(i * PHASE * 3)))
    bass = pcm(6528, lambda i: (1 - exp(-i / 27)) * exp(-i / 2150)
               * (0.83 * sin(i * PHASE) + 0.23 * exp(-i / 1650) * sin(2 * i * PHASE)
                  + 0.15 * exp(-i / 235) * sin(3 * i * PHASE)))
    brush = pcm(2496, lambda i: (1 - exp(-i / 38)) * exp(-i / 530)
                * (0.48 * rng.uniform(-1, 1) + 0.19 * sin(i * 0.67) + 0.13 * sin(i * 1.27)))
    ride = pcm(2048, lambda i: (1 - exp(-i / 9)) * exp(-i / 435)
               * (0.5 * sin(i * 1.08 + 1.1 * sin(i * 1.45)) + 0.23 * sin(i * 0.83)))
    foot = pcm(1728, lambda i: (1 - exp(-i / 29)) * exp(-i / 365)
               * sin(math.tau * (78 * i / DRUM_RATE + 0.95 * (1 - exp(-i / 155)))))
    kit = [("Muted trumpet", horn, 54), ("Felt electric piano", keys, 46),
           ("Plucked upright", bass, 52), ("Snare brush", brush, 53),
           ("Ride tip", ride, 33), ("Soft pedal", foot, 45)]
    melody = [
        [(3, "A2"), (8, "C3"), (13, "D3")],              # Fmaj7
        [(0, "E3"), (8, "C3"), (13, "A2")],              # Dm9
        [(0, "G2"), (5, "A2"), (8, "A#2"), (13, "D3")], # Gm7
        [(0, "C3"), (8, "A#2"), (13, "G2")],             # C7
        [(3, "A2"), (8, "C3"), (13, "E3")],              # Fmaj7
        [(0, "F3"), (8, "D3"), (13, "C3")],              # Bbmaj7
        [(0, "A#2"), (5, "A2"), (8, "G2"), (13, "E2")], # Gm7 / C7
        [(0, "F2"), (8, "C2"), (12, "F2")],              # F6
    ]
    piano = [("E2", "A2", "G2"), ("F2", "A2", "E2"), ("F2", "D2", "A#2"),
             ("E2", "A#1", "D2"), ("E2", "G2", "A2"), ("A2", "F2", "D2"),
             ("D2", "A#1", "E2"), ("A1", "D2", "A2")]
    walk = [("F1", "C2", "E1"), ("D1", "A1", "F#1"), ("G1", "D2", "C#2"),
            ("C2", "G1", "E1"), ("F1", "C2", "A1"), ("A#1", "F1", "G#1"),
            ("G1", "C2", "E1"), ("F1", "C2", "F1")]
    rows = blank_score()
    for bar, notes in enumerate(melody):
        phrase(rows, bar, 0, 1, notes)
        phrase(rows, bar, 1, 2, zip((0, 5, 11), piano[bar]))
        phrase(rows, bar, 2, 3, zip((0, 8, 13), walk[bar]))
        for step, drum in ((0, 6), (5, 5), (8, 4), (13, 5)):
            rows[bar * 16 + step][3] = note_event("C2", drum)
    # Taper the held final note before the downbeat repeats.
    rows[125][0] = bytes((0, 0, 0x0C, 22))
    rows[126][0] = bytes((0, 0, 0x0C, 8))
    rows[127] = [CUT] * 4
    return module("Velvet Rain", kit, rows)


if __name__ == "__main__":
    (MUSIC / "night-signal.mod").write_bytes(night_signal())
    (MUSIC / "velvet-rain.mod").write_bytes(velvet_rain())
