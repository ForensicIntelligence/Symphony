"""Write the original four-channel ProTracker score for Copper Kite."""

import math
from pathlib import Path
import random
import struct


DESTINATION = Path(__file__).resolve().parents[1] / "music" / "copper-kite.mod"
NOTES = "C C# D D# E F F# G G# A A# B".split()
PERIODS = (
    856, 808, 762, 720, 678, 640, 604, 570, 538, 508, 480, 453,
    428, 404, 381, 360, 339, 320, 302, 285, 269, 254, 240, 226,
    214, 202, 190, 180, 170, 160, 151, 143, 135, 127, 120, 113,
)


def note_event(note, instrument, volume=None):
    index = 12 * (int(note[-1]) - 1) + NOTES.index(note[:-1])
    period = PERIODS[index]
    effect = 0 if volume is None else 0xC
    return bytes(((instrument & 0xF0) | (period >> 8), period & 255,
                  ((instrument & 15) << 4) | effect, volume or 0))


def pcm(count, wave):
    # Each instrument has a short fade at the endpoint. Sample data is signed 8 bit.
    return bytes(round(122 * min(1, (count - i - 1) / 80)
                       * max(-1, min(1, wave(i)))) & 255 for i in range(count))


def instruments():
    phase = math.tau / 32
    sin = math.sin
    exp = math.exp
    lead = pcm(12000, lambda i: (1 - exp(-i / 35)) * exp(-i / 4000)
               * (0.82 * sin(i * phase) + 0.2 * sin(2 * i * phase)
                  + 0.21 * exp(-i / 1700) * sin(3 * i * phase)))
    tine = pcm(6400, lambda i: (1 - exp(-i / 13)) * exp(-i / 1380)
               * (0.85 * sin(i * phase) + 0.27 * exp(-i / 620) * sin(4 * i * phase)))
    bass = pcm(4400, lambda i: (1 - exp(-i / 19)) * exp(-i / 1690)
               * (0.79 * sin(i * phase) + 0.26 * sin(2 * i * phase)
                  + 0.18 * sin(3 * i * phase)))

    # Drums are one-shots at tracker C-2 (about 8.29 kHz playback).
    rate = 3546895 / 428
    kick = pcm(1600, lambda i: (1 - exp(-i / 7)) * exp(-i / 480)
               * sin(math.tau * (86 * i / rate + 3.8 * (1 - exp(-i / 130)))))
    rng = random.Random(503)
    rim = pcm(1300, lambda i: (1 - exp(-i / 3)) * exp(-i / 175)
              * (0.46 * rng.uniform(-1, 1) + 0.44 * sin(i * 0.28) + 0.2 * sin(i * 0.55)))
    tick = pcm(560, lambda i: (1 - exp(-i / 3)) * exp(-i / 82)
               * (0.52 * rng.uniform(-1, 1) + 0.48 * sin(i * 1.83)))
    return [
        ("Reed / melody", lead, 58), ("Copper tine / answer", tine, 38),
        ("Round bass", bass, 53), ("Soft kick", kick, 43),
        ("Rim", rim, 48), ("Tick", tick, 27),
    ]


# Sixteenth-note offsets within each bar. Tracker C-2 on a 32-byte wave is ~259 Hz.
MELODY = [
    [(0, "E2"), (3, "G2"), (6, "A2"), (8, "G2"), (12, "C3")],
    [(0, "B2"), (4, "A2"), (7, "E2"), (10, "G2"), (14, "E2")],
    [(0, "F2"), (3, "A2"), (6, "C3"), (10, "A2"), (14, "G2")],
    [(0, "D2"), (4, "G2"), (8, "B2"), (11, "A2"), (14, "G2")],
    [(0, "E2"), (3, "G2"), (6, "A2"), (8, "G2"), (12, "E3")],
    [(0, "D3"), (4, "C3"), (7, "A2"), (10, "G2"), (14, "E2")],
    [(0, "F2"), (3, "A2"), (6, "C3"), (8, "B2"), (12, "D3"), (14, "B2")],
    [(0, "C3"), (6, "G2"), (8, "E2"), (12, "C2")],
]
COUNTER = [
    ("G1", "E2", "G1", "D2"), ("E2", "C2", "G1", "C2"),
    ("C2", "F2", "C2", "E2"), ("B1", "D2", "G1", "D2"),
    ("G1", "E2", "G1", "E2"), ("E2", "A1", "C2", "E2"),
    ("C2", "F2", "D2", "G2"), ("E2", "C2", "G1", "E2"),
]
BASS = [
    ("C1", "G1", "C2", "G1"), ("A1", "E1", "A1", "G1"),
    ("F1", "C2", "F1", "A1"), ("G1", "D2", "G1", "B1"),
    ("C1", "G1", "C2", "B1"), ("A1", "E1", "A1", "G1"),
    ("F1", "C2", "G1", "B1"), ("C1", "G1", "C1", "C1"),
]


def make_mod():
    samples = instruments()
    data = bytearray(b"Copper Kite".ljust(20, b"\0"))
    for index in range(31):
        name, waveform, volume = samples[index] if index < len(samples) else ("", b"", 0)
        data.extend(struct.pack(">22sHBBHH", name.encode(), len(waveform) // 2,
                                0, volume, 0, 1))
    data.extend(bytes((2, 0, 0, 1)) + bytes(126) + b"M.K.")

    rows = [[bytes(4) for _ in range(4)] for _ in range(128)]
    for bar, melody in enumerate(MELODY):
        base = bar * 16
        for offset, note in melody:
            rows[base + offset][0] = note_event(note, 1)
        for offset, note in zip((2, 6, 10, 14), COUNTER[bar]):
            rows[base + offset][1] = note_event(note, 2)
        for offset, note in zip((0, 6, 8, 14), BASS[bar]):
            rows[base + offset][2] = note_event(note, 3, 40 if offset == 14 else 53)
        for offset, sample in ((0, 4), (2, 6), (4, 5), (6, 6),
                               (8, 4), (10, 6), (12, 5), (14, 6)):
            rows[base + offset][3] = note_event("C2", sample)
        if bar in (3, 6):
            rows[base + 15][3] = note_event("C2", 5, 23)
    # Rest after the cadence; the next downbeat can start from silence.
    for channel in range(4):
        rows[-2][channel] = bytes((0, 0, 0x0C, 0))

    data.extend(b"".join(event for row in rows for event in row))
    data.extend(b"".join(waveform for _, waveform, _ in samples))
    return bytes(data)


if __name__ == "__main__":
    DESTINATION.write_bytes(make_mod())
