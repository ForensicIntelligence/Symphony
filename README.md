# Symphony for Apple II · 0.5.1

Three original four-channel ProTracker songs and the first Winamp demo recording share one 140 KiB boot floppy. A 48 KiB Apple II mixes the four voices when you select a track and plays the result through its built-in speaker.

## Play in Virtual ][

Insert `symphony-0.5.1.dsk` in drive 1 of a 16-sector Disk II controller, normally in slot 6. Choose an Apple II+ or IIe with at least 48 KiB, select **Regular Speed**, and cold-restart the virtual machine. If Virtual ][ handles disk images on your Mac, double-clicking the image also opens it in the emulator. [Virtual ][ disk instructions](https://www.virtualii.com/VirtualIIHelp/virtual_II_help.html#DiskDrives)

**Copper Kite** starts automatically. Press **→** for the next selection or **←** for the previous one. The list wraps in both directions. The three songs loop until you change tracks. From Copper Kite, press **←** to hear the Winamp demo. It plays three times and goes silent. Both arrows still work. Selecting the demo again starts a fresh set of three plays.

| Selection | What you hear |
| --- | --- |
| Copper Kite | Reed melody, plucked counterline, bass and drums |
| Night Signal | Pulse lead, arpeggiated synth, motor bass and electronic drums |
| Velvet Rain | Muted trumpet, electric piano, upright bass and brushed percussion |
| Winamp Really Whips | JJ McKay’s original Winamp 1.91 demo for Nullsoft |

## From four voices to one speaker

The build renders the four channels of each ProTracker module separately. It stores a sequence of one-byte indices into a 256-entry dictionary. Each dictionary entry describes four successive sample times. For each time, the entry stores four amplitude indices, one per voice. A voice’s four-bit index selects one of 16 signed amplitude values. The Winamp recording uses the first voice and assigns silence to the other three. Before encoding that recording, the build soft-limits its peaks. In regular-speed Virtual ][ captures, the active words measured −28.81 dBFS RMS versus −28.78 dBFS for Copper Kite, a gain of 2.97 dB over version 0.5.0. The comparison uses the 100 Hz–4 kHz band and excludes pauses.

When the disk driver loads a selection, the **6502** looks up and adds the four signed amplitudes at each of the 1,024 dictionary positions. It applies a common gain curve, then writes pointers to the matching speaker routines over the amplitude indices in RAM. During playback each byte of the stream selects four successive mixed levels.

The built-in speaker has two electrical states. A read from `$C030` toggles the state. The player represents 25 amplitudes by varying the widths of two pulses per sample. At the nominal 1.023 MHz clock, each pulse period lasts 51 cycles, giving about 20,059 pulses and 10,029 samples per second. Each eight-bar song loops in 15.42 seconds. One complete demo pass, including the short rest, lasts 4.19 seconds. The third pass ends on its final falling edge, then the player polls the keyboard in silence.

## Disk and boot timing

The image has 35 tracks of 16 sectors, each 256 bytes, in DOS disk-image order. It boots a custom 256-byte first stage. The resident driver uses the Disk II ROM to read interleaved sectors. For each selection it loads the shared player pages at `$1000` and appends the selected data. The result fits in the `$1000–$BFFF` RAM window. The drive stops during playback. The 6502 also polls the keyboard and animates the border by alternating between two text pages.

The release uses 554 of 560 sectors, including 15 pages of shared program code. With rotational Disk II timing, an emulated Apple II+ reached its first speaker pulse 7.29 seconds after cold reset.

## Build

Use Python 3.10 or later with NumPy and the cc65 tools `ca65` and `ld65` on your PATH. The release build used Python 3.13.14, NumPy 2.5.5 and cc65 2.19. From the extracted source directory, run

```sh
python3 tools/build.py
```

The builder writes `dist/symphony-0.5.1.dsk`. Per-track assembly inputs and expected pulse widths go in `build/v0.5.1/`. The three playable source modules and the 22,050 Hz, 16-bit mono `winamp-really-whips.wav` input are in `music/`. To regenerate the modules from the scores, run `python3 tools/music_score.py` and `python3 tools/music_album.py`.

**Recording provenance.** The Winamp 1.91 installer introduced `DEMO.MP3` and playback on first run. Its embedded recording credits JJ McKay and says “Made exclusively for Nullsoft.” The 15,592-byte MP3 extracted from that installer matches the Internet Archive copy byte for byte. Its SHA-1 is `7070aa10aad2149118328092cd311af1e692e00b`, its SHA-256 is `9a73f1818ba770a1c70236364daa55dbfdc3d1b761bde33c86f54d17ff5ebd18`, and the installer MD5 is `440d692a90cbea65ba1709e8483cc949`. The build uses the included PCM decode. [Archived recording](https://archive.org/details/winamp-demo) · [Winamp 1.91 installer and changelog](https://www.oldversion.com/software/winamp/winamp-1-91/)

## Verify

After building, run the ROM and CPU checks with Go 1.26 or later.

```sh
cd tests
go run . -model 2plus -slot 6 -disk ../dist/symphony-0.5.1.dsk -work ../build/v0.5.1
go run . -model 2enh -slot 5 -disk ../dist/symphony-0.5.1.dsk -work ../build/v0.5.1
```

The verifier cold-boots the disk, compares each loaded program with its linked binary, independently mixes the voices, and checks all 1,024 gate addresses written by the Apple. It compares every speaker pulse through two complete music loops and their wrap seams. For the demo it checks three complete plays and a fourth pass’s worth of silence. It also exercises the title display, both border phases, all eight arrow transitions, both wraps, ignored keys, and navigation after the last demo pulse.

Symphony is a Forensic Intelligence, Ltd. project. [Project page](https://www.forensicintelligence.ca/symphony/)
