"""Pack four tracker voices into a small dictionary for the Apple II mixer."""
import wave

import numpy as np

from music_render import render_voices


def sampled_voices(module, sample_rate):
    oversample = 4
    voices = render_voices(module, sample_rate * oversample)
    return filtered_channels(voices, oversample)


def sampled_speech(path, sample_rate):
    with wave.open(str(path), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getcomptype()) != (1, 2, "NONE"):
            raise ValueError("Expected a 16-bit mono PCM signature")
        rate = audio.getframerate()
        pcm = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2") / 32768.0
    oversample = 4
    positions = np.arange(round(len(pcm) * sample_rate * oversample / rate)) * rate / (sample_rate * oversample)
    voice = np.interp(positions, np.arange(len(pcm)), pcm)
    # The fourth selection uses exactly one channel of the same mixer.
    voice = np.pad(voice, (round(.08 * sample_rate * oversample),
                           round(.22 * sample_rate * oversample)))
    mono = filtered_channels([voice], oversample)
    # The voice has higher peaks relative to its average level than the tunes.
    # Soft-limit these peaks before dictionary coding to bring the spoken
    # words up about 3 dB through the same fixed-gain Apple speaker player.
    peak = np.max(np.abs(mono))
    if peak:
        mono = np.tanh(1.95 * mono / peak)
    return np.pad(mono, ((0, 0), (0, 3)))


def filtered_channels(voices, oversample):
    t = np.arange(-64, 65)
    cutoff = 0.44 / oversample
    kernel = np.sinc(2 * cutoff * t) * np.blackman(len(t))
    kernel /= kernel.sum()
    return np.column_stack([np.convolve(voice, kernel, mode="same")[::oversample]
                            for voice in voices])


def nearest(groups, centers):
    labels = np.empty(len(groups), dtype=np.uint8)
    for start in range(0, len(groups), 512):
        batch = groups[start:start + 512]
        distance = (batch[:, 0, None] - centers[:, 0]) ** 2
        for column in range(1, groups.shape[1]):
            distance += (batch[:, column, None] - centers[:, column]) ** 2
        labels[start:start + len(batch)] = distance.argmin(axis=1)
    return labels


def group_labels(features):
    rng = np.random.default_rng(6502)
    centers = features[rng.choice(len(features), 256, replace=False)].copy()
    centers[0] = 0
    for _ in range(16):
        labels = nearest(features, centers)
        counts = np.bincount(labels, minlength=256)
        populated = counts > 0
        updated = centers.copy()
        for column in range(features.shape[1]):
            sums = np.bincount(labels, weights=features[:, column], minlength=256)
            updated[populated, column] = sums[populated] / counts[populated]
        empty = np.flatnonzero(~populated)
        if len(empty):
            errors = ((features - updated[labels]) ** 2).sum(axis=1)
            worst = np.argsort(-errors, kind="stable")
            updated[empty] = features[worst[:len(empty)]]
        updated[0] = 0
        centers = updated
    return nearest(features, centers)


def level_curve():
    # Lookup by the low byte of a signed sum. The actual Apple mixer uses
    # this same curve after it adds the four signed voice amplitudes.
    sums = np.arange(256).astype(np.int8).astype(float)
    return np.rint(12 + 12 * np.tanh(3.5 * sums / 96)).astype(np.uint8)


def encode_voices(voices):
    """Find a shared dictionary while preserving the four channel contributions."""
    voices = np.pad(voices, ((0, -len(voices) % 4), (0, 0)))
    groups = voices.reshape(-1, 4, 4)  # codeword, time, channel
    # Score the perceptual error of a candidate AND how well it preserves
    # each instrument. The reference projection is only an encoder metric.
    # The disk stores four channel indices per time point, never these sums.
    reference = groups.sum(axis=2)
    peak = max(np.max(np.abs(reference)), 1e-9)
    groups *= 96 / peak
    target = 12 * np.tanh(3.5 * reference / peak)
    features = np.column_stack((target, 0.11 * groups.mean(axis=1))).astype(np.float32)
    labels = group_labels(features)
    counts = np.maximum(1, np.bincount(labels, minlength=256))
    averages = np.empty((256, 4, 4))
    desired = np.empty((256, 4))
    for tick in range(4):
        desired[:, tick] = 12 + np.bincount(labels, weights=target[:, tick], minlength=256) / counts
        for channel in range(4):
            averages[:, tick, channel] = np.bincount(
                labels, weights=groups[:, tick, channel], minlength=256) / counts
    averages[0] = 0
    desired[0] = 12

    # Each independent channel has a signed palette, including true silence.
    # Nonuniform spacing gives quiet instruments finer resolution.
    palettes = np.empty((4, 16), dtype=np.int16)
    steps = np.arange(-8, 8)
    for channel in range(4):
        values = averages[:, :, channel]
        span = np.where(steps < 0, abs(values.min()), abs(values.max()))
        x = steps / np.where(steps < 0, 8, 7)
        palettes[channel] = np.rint(np.sign(x) * np.abs(x) ** 1.3 * span).clip(-127, 127)
    curve = level_curve()
    # Search the four nearest palette values per voice, scoring both the
    # voice errors and the expected output of the target's nonlinear gain.
    choices = np.indices((4, 4, 4, 4)).reshape(4, -1).T
    channels = np.arange(4)
    codes = np.empty((256, 4, 4), dtype=np.uint8)
    for entry in range(256):
        for tick in range(4):
            actual = averages[entry, tick]
            near = np.argsort(np.abs(palettes - actual[:, None]), axis=1, kind="stable")[:, :4]
            indices = near[channels, choices]
            values = palettes[channels, indices]
            total = values.sum(axis=1)
            level_error = curve[total % 256].astype(float) - desired[entry, tick]
            cost = level_error**2 + 0.009 * ((values - actual) ** 2).sum(axis=1)
            cost[(total < -128) | (total > 127)] = np.inf
            if not np.isfinite(cost).any():
                raise ValueError("No representable four-voice sum")
            codes[entry, tick] = indices[cost.argmin()]
    codes[0] = 8
    # In disk order each phase is two 256-byte pages. Each byte stores two
    # voices, first voice in the high nibble. The Apple rewrites both pages
    # in place as it builds its speaker dispatch table.
    nibbles = codes.transpose(1, 2, 0)
    packed = (nibbles[:, 0::2] << 4) | nibbles[:, 1::2]
    mixed_levels = curve[palettes[channels, codes].sum(axis=2) % 256]
    recovered = mixed_levels[labels].astype(float) - 12
    snr = 20 * np.log10(np.linalg.norm(target) / np.linalg.norm(target - recovered))
    print(f"  Four-voice coding SNR {snr:.1f} dB")
    return labels, packed, palettes.astype(np.int8), mixed_levels
