#!/usr/bin/env python3
"""Build the three-song jukebox and spoken signature for a 48K Apple II and a 16-sector Disk II."""
import argparse
from pathlib import Path
import shutil
import subprocess

import numpy as np

from pwm_kernels import PERIOD, WIDTH_PAIRS, write_kernels
from voice_encoder import encode_voices, level_curve, sampled_speech, sampled_voices

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.5.1"
CPU_HZ = 1_023_000
PCM_RATE = CPU_HZ / (2 * PERIOD)
SONGS = (("copper-kite", "Copper Kite"), ("night-signal", "Night Signal"),
         ("velvet-rain", "Velvet Rain"), ("winamp-really-whips", "Winamp Really Whips"))
# Disk II address-field ID -> sector offset in a DOS-order image.
PHYS_TO_FILE = (0, 7, 14, 6, 13, 5, 12, 4, 11, 3, 10, 2, 9, 1, 8, 15)
READ_ORDER = (0, 2, 4, 6, 8, 10, 12, 14, 1, 3, 5, 7, 9, 11, 13, 15)


def assemble(source, base, work, defines=()):
    name = source.stem
    config = work / f"{name}.cfg"
    config.write_text(
        f"MEMORY {{ RAM: start = ${base:04x}, size = ${0xc000 - base:04x}; }}\n"
        "SEGMENTS { CODE: load = RAM, type = ro; }\n")
    subprocess.run(["ca65", str(source), "-I", str(ROOT), "-I", ".", "--bin-include-dir", ".",
                    *defines, "-o", f"{name}.o"], cwd=work, check=True)
    subprocess.run(["ld65", "-C", config.name, f"{name}.o", "-o", f"{name}.bin"],
                   cwd=work, check=True)
    return (work / f"{name}.bin").read_bytes()


def build_song(slug, title, work):
    print(title, flush=True)
    work.mkdir(parents=True, exist_ok=True)
    if slug == "winamp-really-whips":
        voices = sampled_speech(ROOT / "music" / f"{slug}.wav", PCM_RATE)
    else:
        voices = sampled_voices((ROOT / "music" / f"{slug}.mod").read_bytes(), PCM_RATE)
    labels, packed, palettes, reference_levels = encode_voices(voices)
    labels = np.pad(labels, (0, -len(labels) % 256), constant_values=0)
    (work / "sound.inc").write_text(
        f"STREAM_PAGES = {len(labels) // 256}\n")
    (work / "voice-pairs.bin").write_bytes(packed.tobytes())
    (work / "voice-palettes.bin").write_bytes(palettes.tobytes())
    (work / "stream.bin").write_bytes(labels.reshape(-1, 256)[:, ::-1].tobytes())
    write_kernels(work)
    # Expected values only for the test harness. Neither the level array nor
    # this trace is included on disk. The running Apple has to mix the voices.
    pairs = np.asarray(WIDTH_PAIRS, dtype=np.uint8)[reference_levels[labels]]
    if slug == "winamp-really-whips" and not np.all(pairs[-1] == WIDTH_PAIRS[12]):
        raise ValueError("The finite encore needs a silent final codeword")
    (work / "widths.bin").write_bytes(pairs.tobytes())
    player = assemble(ROOT / "player.s", 0x1000, work)
    if len(player) > 176 * 256:
        raise ValueError(f"{title} exceeds the 48K player RAM window")
    return player


def put_blocks(image, start, data):
    if len(data) % 256 or start * 256 + len(data) > len(image):
        raise ValueError("Disk region exceeds image or has a partial sector")
    for block in range(len(data) // 256):
        track, position = divmod(start + block, 16)
        sector = (READ_ORDER[position] + 3 * track) % 16
        offset = (track * 16 + PHYS_TO_FILE[sector]) * 256
        image[offset:offset + 256] = data[block * 256:(block + 1) * 256]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / f"dist/symphony-{VERSION}.dsk")
    parser.add_argument("--work", type=Path, default=ROOT / f"build/v{VERSION}")
    args = parser.parse_args()
    for tool in ("ca65", "ld65"):
        if not shutil.which(tool):
            parser.exit(1, f"Missing {tool}; put the cc65 tools on PATH.\n")
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    (work / "mix-levels.bin").write_bytes(level_curve().tobytes())
    songs = [build_song(slug, title, work / slug) for slug, title in SONGS]
    # Store the identical program prefix once. The resident loader reads
    # this span and one selected data span to reconstruct the linked image.
    # Detect equality at build time, so any code addition stays safe.
    pages = 0
    while all((pages + 1) * 256 <= len(song) for song in songs):
        page = slice(pages * 256, (pages + 1) * 256)
        if any(song[page] != songs[0][page] for song in songs[1:]):
            break
        pages += 1
    if pages == 0:
        raise ValueError("No common program pages")
    boundary = pages * 256
    spans = [songs[0][:boundary], *(song[boundary:] for song in songs)]
    image = bytearray(35 * 16 * 256)
    start = 5  # Sector zero boots and the next four pages load the resident OS.
    positions = []
    for span in spans:
        data = span + bytes(-len(span) % 256)
        if not data:
            raise ValueError("Empty disk span")
        track, index = divmod(start, 16)
        positions.append((track, index, len(data) // 256))
        put_blocks(image, start, data)
        start += len(data) // 256
    with (work / "layout.inc").open("w") as layout:
        for index, name in enumerate(("region_tracks", "region_indices", "region_pages")):
            layout.write(name + ": .byte " + ", ".join(str(p[index]) for p in positions) + "\n")
    boot = assemble(ROOT / "boot.s", 0x0800, work)
    resident = assemble(ROOT / "reload.s", 0x0c00, work)
    if len(boot) != 256 or boot[0] != 1 or len(resident) != 1024:
        raise ValueError("Unexpected bootstrap or resident driver size")
    put_blocks(image, 0, boot + resident)
    print(f"{pages} shared program pages, {start} of 560 disk sectors used")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(image)
    print(f"{args.output} ({len(image):,} bytes, three songs plus speech, {PCM_RATE:.1f} samples/s)")


if __name__ == "__main__":
    main()
