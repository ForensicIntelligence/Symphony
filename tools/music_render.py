"""Sample the four separate ProTracker channels used by the music disk."""

from __future__ import annotations

from array import array
from dataclasses import dataclass
import math
import struct


@dataclass
class Sample:
    pcm: array
    volume: int


@dataclass
class Voice:
    sample: Sample | None = None
    phase: float = 0.0
    step: float = 0.0
    volume: int = 0

    def mix(self, out, begin, end):
        if self.sample is None or self.step == 0:
            return
        pcm = self.sample.pcm
        phase = self.phase
        step = self.step
        gain = self.volume / (64 * 128)
        # One extra zero at the end of each sample makes interpolation fade to zero.
        for i in range(begin, end):
            j = int(phase)
            if j >= len(pcm) - 1:
                break
            out[i] += gain * (pcm[j] + (phase - j) * (pcm[j + 1] - pcm[j]))
            phase += step
        self.phase = phase


def render_voices(data: bytes, sample_rate: float) -> list[list[float]]:
    """Sample one pass of the four channels separately with their tracker volumes.

    Reads the order table, pattern events and signed sample data from the module.
    Supports fixed speed 6 at 125 BPM, untuned one-shot instruments, ordinary
    note triggers, and Cxx. Rejects effects and sample features outside that subset.
    """
    if not math.isfinite(sample_rate) or sample_rate <= 0:
        raise ValueError("Sample rate must be positive and finite")
    if len(data) < 1084 or data[1080:1084] != b"M.K.":
        raise ValueError("Expected a four-channel, 31-instrument M.K. module")
    order_count = data[950]
    if not 1 <= order_count <= 128:
        raise ValueError("Invalid song length")
    orders = data[952:952 + order_count]
    offset = 1084 + (max(orders) + 1) * 1024
    if offset > len(data):
        raise ValueError("Truncated pattern data")
    samples = []
    for n in range(31):
        words, tune, volume, loop_start, loop_words = struct.unpack_from(
            ">HBBHH", data, 42 + 30 * n)
        if tune or volume > 64 or loop_start or loop_words > 1:
            raise ValueError(f"Unsupported finetune, volume or loop in instrument {n + 1}")
        end = offset + 2 * words
        if end > len(data):
            raise ValueError("Truncated instrument sample")
        samples.append(Sample(array("b", data[offset:end] + b"\0"), volume))
        offset = end

    frames_per_row = sample_rate * (6 * 2.5 / 125)
    frames = round(len(orders) * 64 * frames_per_row)
    outputs = [[0.0] * frames for _ in range(4)]
    voices = [Voice() for _ in range(4)]
    for position, pattern in enumerate(orders):
        for row in range(64):
            absolute_row = position * 64 + row
            start = round(absolute_row * frames_per_row)
            end = round((absolute_row + 1) * frames_per_row)
            for channel, voice in enumerate(voices):
                i = 1084 + pattern * 1024 + row * 16 + channel * 4
                a, b, c, d = data[i:i + 4]
                period = (a & 15) << 8 | b
                instrument = (a & 0xF0) | (c >> 4)
                effect = c & 15
                if instrument:
                    if instrument > 31 or not period:
                        raise ValueError("Expected a note period with a valid instrument")
                    voice.sample = samples[instrument - 1]
                    voice.volume = voice.sample.volume
                if period:
                    voice.phase = 0.0
                    voice.step = 3546895 / (period * sample_rate)  # PAL Paula clock
                if effect == 0xC and d <= 64:
                    voice.volume = d
                elif effect or d:
                    raise ValueError(f"Unsupported tracker effect {effect:X}{d:02X}")
                voice.mix(outputs[channel], start, end)
    return outputs
