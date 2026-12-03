// Boot the release image through an emulated Apple II motherboard and Disk II
// controller. Compare code and stream bytes before executing the player.
package main

import (
	"flag"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"strings"

	apple2 "github.com/ivanizag/izapple2"
	"github.com/ivanizag/izapple2/screen"
)

const (
	loaderEntry    = 0x0c00
	selectedSong   = 0x0c03
	playerEntry    = 0x1000
	cyclesPerPulse = 51
	demoTitle      = "Winamp Really Whips"
)

type speakerCapture struct {
	edges []uint64
}

func (capture *speakerCapture) PushLevel(cycle uint64, _ float32) {
	capture.edges = append(capture.edges, cycle)
}

func readFile(path string) []byte {
	data, err := os.ReadFile(path)
	if err != nil {
		log.Fatal(err)
	}
	return data
}

// Check visible RAM only. The eight non-video bytes between row groups
// can hold unrelated data on an Apple II.
func verifyTitle(machine *apple2.Apple2, song track) {
	video := machine.GetVideoSource()
	pageA := video.GetTextMemory(false, false)
	pageB := video.GetTextMemory(true, false)
	for row := range 24 {
		offset := (row%8)*128 + (row/8)*40
		for col := range 40 {
			a, b := pageA[offset+col], pageB[offset+col]
			if row > 0 && row < 23 && col > 0 && col < 39 {
				if a != b {
					log.Fatalf("title interior differs at row %d, column %d", row, col)
				}
				continue
			}
			// The two frames reverse normal and inverse space, with adjacent
			// border cells always in opposite phases.
			want := byte(0x20)
			if (col+row)%2 != 0 {
				want = 0xa0
			}
			if a != want || b != want^0x80 {
				log.Fatalf("border at row %d, column %d: got %02x/%02x, expected %02x/%02x",
					row, col, a, b, want, want^0x80)
			}
		}
	}
	visible := machine.ScreenText()
	first := (13%8)*128 + (13/8)*40 + 1
	var titleRow strings.Builder
	for _, cell := range pageA[first : first+38] {
		titleRow.WriteByte(cell & 0x7f)
	}
	wantTitle := song.title
	if !video.SupportsLowercase() {
		wantTitle = strings.ToUpper(wantTitle)
	}
	if got := strings.TrimSpace(titleRow.String()); got != wantTitle {
		log.Fatalf("row 13 title is %q, expected %q", got, wantTitle)
	}
	phrases := []string{"Forensic Intelligence, Ltd.", "Symphony", "www.forensicintelligence.ca/symphony/"}
	if song.directory != "" {
		phrases = append(phrases, "Left / Right arrows change song")
		if song.title == demoTitle {
			phrases = append(phrases, "The original Winamp 1.91 demo.", "JJ McKay, recorded for Nullsoft.",
				"One voice uses the same Apple mixer.", "Three plays, then silence. Use arrows.")
		} else {
			phrases = append(phrases, "Our OS sums four MOD voices on this")
		}
	}
	for _, phrase := range phrases {
		if !video.SupportsLowercase() {
			phrase = strings.ToUpper(phrase)
		}
		if !strings.Contains(visible, phrase) {
			log.Fatalf("title text missing %q", phrase)
		}
	}
	fmt.Println("matched title text and identical interiors, verified alternating phases of all 124 border cells")
}

// Each cell has a leading edge and a trailing edge. Their separation sets
// the speaker pulse width. The next leading edge must be exactly one cell
// later, including when playback wraps around to the beginning of the song.
func verifyPlayback(machine *apple2.Apple2, song track, waitForSilence bool) {
	widths := song.widths
	cells := 2 * len(widths)
	if waitForSilence {
		cells = 3 * len(widths)
	}
	requiredEdges := 2 * cells
	if !waitForSilence {
		requiredEdges++ // The leading edge of pass three must arrive on time.
	}
	capture := speakerCapture{edges: make([]uint64, 0, requiredEdges+2048)}
	machine.GetAudioSources()[0].SetAudioSink(&capture)
	playbackCycles := uint64(len(widths)) * cyclesPerPulse
	deadline := machine.GetCycles() + uint64(cells)*cyclesPerPulse + 2_000_000
	var flips int
	var previousPage uint32
	for len(capture.edges) < requiredEdges && machine.GetCycles() < deadline {
		machine.RunCycles(8192)
		if len(capture.edges) != 0 {
			mode := machine.GetVideoSource().GetCurrentVideoMode()
			if mode&screen.VideoBaseMask != screen.VideoText40 {
				log.Fatalf("unexpected video mode %04x during playback", mode)
			}
			page := mode & screen.VideoSecondPage
			if page != previousPage {
				flips++
				previousPage = page
			}
		}
	}
	if flips < 2 {
		log.Fatalf("expected alternating title pages during playback, observed %d page changes", flips)
	}
	fmt.Printf("observed %d title page changes during playback\n", flips)
	verifyTitle(machine, song)
	if len(capture.edges) < requiredEdges {
		log.Fatalf("playback stalled after %d of %d expected speaker edges at $%04x",
			len(capture.edges), requiredEdges, machine.GetPC())
	}
	for i := 0; i < cells; i++ {
		start, trailing := capture.edges[2*i], capture.edges[2*i+1]
		if width := trailing - start; width != uint64(widths[i%len(widths)]) {
			log.Fatalf("cell %d/%d: pulse width %d cycles, expected %d", i%len(widths), len(widths), width, widths[i%len(widths)])
		}
		if i > 0 {
			if period := start - capture.edges[2*i-2]; period != cyclesPerPulse {
				log.Fatalf("cell %d/%d: leading edges %d cycles apart, expected %d", i%len(widths), len(widths), period, cyclesPerPulse)
			}
		}
	}
	if waitForSilence {
		machine.RunCycles(playbackCycles + 1024)
		if len(capture.edges) != requiredEdges {
			log.Fatalf("%s: expected silence after exactly three plays, found %d extra speaker edges",
				song.title, len(capture.edges)-requiredEdges)
		}
		fmt.Printf("%s: three complete plays followed by %d quiet cycles\n", song.title, playbackCycles)
	} else {
		if gap := capture.edges[2*cells] - capture.edges[2*cells-2]; gap != cyclesPerPulse {
			log.Fatalf("%s: final loop seam lasted %d cycles", song.title, gap)
		}
		if song.title == demoTitle {
			// Press the next arrow midway through the third pass on this visit.
			machine.RunCycles(playbackCycles / 2)
			if got := len(capture.edges); got < 5*len(widths) || got > 5*len(widths)+1024 {
				log.Fatalf("expected an active third pass before arrow, captured %d edges", got)
			}
		}
	}
	fmt.Printf("first music edge at cycle %d; verified %d cells, each pass %d cycles\n", capture.edges[0], cells, playbackCycles)
}

type track struct {
	title     string
	payload   []byte
	widths    []byte
	directory string
}

func readTrack(title, directory, payloadPath, widthsPath string) track {
	song := track{title: title, directory: directory, payload: readFile(payloadPath), widths: readFile(widthsPath)}
	if len(song.payload) == 0 || len(song.payload) > 0xc000-playerEntry || len(song.widths) == 0 {
		log.Fatalf("invalid payload or pulse stream for %s", title)
	}
	for i, width := range song.widths {
		if width == 0 || width >= cyclesPerPulse {
			log.Fatalf("%s: invalid pulse width %d at cell %d", title, width, i)
		}
	}
	return song
}

// An actual key arrives on a read of $C000. The next strobe-ready read
// tells us the Apple has cleared the high bit via $C010.
type keyboard struct {
	pending      byte
	acknowledged bool
}

func (k *keyboard) GetKey(strobeReady bool) (byte, bool) {
	if !strobeReady {
		return 0, false
	}
	if k.pending != 0 {
		ch := k.pending
		k.pending = 0
		k.acknowledged = false
		return ch, true
	}
	k.acknowledged = true
	return 0, false
}

func waitPC(machine *apple2.Apple2, address uint16, timeout uint64) {
	deadline := machine.GetCycles() + timeout
	for machine.GetPC() != address {
		if machine.GetCycles() > deadline {
			log.Fatalf("timeout waiting for $%04x: PC=$%04x, disk track %d sector %d", address, machine.GetPC(), machine.Peek(0x41), machine.Peek(0x3d))
		}
		machine.RunCycles(1)
	}
}

const mixerEntry = 0x0e00

func word(machine *apple2.Apple2, address uint16) uint16 {
	return uint16(machine.Peek(address)) | uint16(machine.Peek(address+1))<<8
}

// The 6502 replaces the packed four-voice codebook with its own gate
// addresses in place. Snapshot the source at the actual mix entry, perform
// an independent signed sum, then inspect every rewritten byte before sound.
func verifyMix(machine *apple2.Apple2, title string) {
	waitPC(machine, mixerEntry, 2_000_000)
	table, gains, gates := word(machine, 0x10), word(machine, 0x12), word(machine, 0x14)
	if table < playerEntry || uint32(table)+2048 > 0xc000 || gains < playerEntry || gates < playerEntry {
		log.Fatalf("%s: unexpected codebook, palette or gate table addresses %04x/%04x/%04x", title, table, gains, gates)
	}

	var result [2048]byte
	var affected, nonzero [4]int
	for phase := range 4 {
		base := phase * 512
		for i := range 256 {
			first := machine.Peek(table + uint16(base+i))
			second := machine.Peek(table + uint16(base+256+i))
			var parts [4]int
			total := 0
			for channel, index := range [4]byte{first >> 4, first & 15, second >> 4, second & 15} {
				parts[channel] = int(int8(machine.Peek(gains + uint16(channel*16+int(index)))))
				total += parts[channel]
				if parts[channel] != 0 {
					nonzero[channel]++
				}
			}
			level := machine.Peek(0xf00 + uint16(byte(total)))
			if level >= 25 {
				log.Fatalf("%s: invalid gain curve output %d", title, level)
			}
			for channel, v := range parts {
				if machine.Peek(0xf00+uint16(byte(total-v))) != level {
					affected[channel]++
				}
			}
			addressIndex := uint16(level)
			if phase == 3 {
				addressIndex += 50
			}
			result[base+i] = machine.Peek(gates + addressIndex)
			result[base+256+i] = machine.Peek(gates + 25 + addressIndex)
		}
	}
	active := 0
	for ch, count := range nonzero {
		if count != 0 {
			if affected[ch] == 0 {
				log.Fatalf("%s: voice %d has no effect on any mixed amplitude", title, ch+1)
			}
			active++
		}
	}
	wantActive := 4
	if title == demoTitle {
		wantActive = 1
	}
	if active != wantActive {
		log.Fatalf("%s: expected %d active voices, found %d: %v", title, wantActive, active, nonzero)
	}
	// Stop before the first speaker instruction, preserving its edge for
	// the separate two-loop hardware timing comparison.
	deadline := machine.GetCycles() + 2_000_000
	for {
		pc := machine.GetPC()
		if machine.Peek(pc) == 0x2c && word(machine, pc+1) == 0xc030 {
			break
		}
		if machine.GetCycles() > deadline {
			log.Fatalf("%s: mixer never reached first speaker pulse", title)
		}
		machine.RunCycles(1)
	}
	for i, want := range result {
		if got := machine.Peek(table + uint16(i)); got != want {
			log.Fatalf("%s: runtime four-voice mix differs at $%04x: got %02x, want %02x", title, table+uint16(i), got, want)
		}
	}
	fmt.Printf("%s: matched all 1,024 mixed gates; per-voice affected amplitudes %v\n", title, affected)
}

func loaded(machine *apple2.Apple2, slot int, song track) {
	waitPC(machine, playerEntry, 25_000_000)
	for i, expected := range song.payload {
		address := uint16(playerEntry + i)
		if actual := machine.Peek(address); actual != expected {
			log.Fatalf("%s: loaded RAM differs at $%04x: expected %02x, read %02x",
				song.title, address, expected, actual)
		}
	}
	if power := machine.GetCards()[slot].GetInfo()["power"]; power != "false" {
		log.Fatalf("%s: floppy motor still on at player entry", song.title)
	}
	fmt.Printf("%s: matched %d loaded bytes at cycle %d\n", song.title, len(song.payload), machine.GetCycles())
}

func unrelatedKey(machine *apple2.Apple2, keys *keyboard, current byte, silent bool) {
	capture := &speakerCapture{}
	machine.GetAudioSources()[0].SetAudioSink(capture)
	keys.pending = 'Q'
	keys.acknowledged = false
	deadline := machine.GetCycles() + 2_000_000
	for keys.pending != 0 || !keys.acknowledged {
		if machine.GetPC() == loaderEntry || machine.Peek(selectedSong) != current {
			log.Fatal("unrelated key changed song or invoked the loader")
		}
		if machine.GetCycles() > deadline {
			log.Fatal("keyboard strobe did not clear after an unrelated key")
		}
		machine.RunCycles(1)
	}
	if silent && len(capture.edges) != 0 {
		log.Fatal("unrelated key restarted the speaker")
	}
	if !silent && len(capture.edges) < 2 {
		log.Fatal("speaker stopped while ignoring an unrelated key")
	}
}

func main() {
	image := flag.String("disk", "", "DOS-order floppy image to boot")
	work := flag.String("work", "", "build directory containing player binaries and per-track traces")
	payloadPath := flag.String("payload", "", "linked player binary for testing a single-track image")
	widthsPath := flag.String("widths", "", "expected pulse widths for a single-track image")
	tracks := flag.Int("tracks", 4, "number of jukebox items (3 for the earlier music-only image)")
	model := flag.String("model", "2plus", "Apple II model (2plus or 2enh)")
	slot := flag.Int("slot", 6, "Disk II boot controller slot")
	flag.Parse()
	if *image == "" || (*tracks != 3 && *tracks != 4) || *slot < 1 || *slot > 7 || (*work == "" && (*payloadPath == "" || *widthsPath == "")) {
		flag.Usage()
		os.Exit(2)
	}
	if len(readFile(*image)) != 35*16*256 {
		log.Fatal("expected a 35-track 16-sector floppy")
	}
	config := map[string]string{
		"s3": "empty", "s6": "empty", "s7": "empty", "startTime": "1985-01-01",
	}
	config[fmt.Sprintf("s%d", *slot)] = fmt.Sprintf("diskii,disk1=%q", *image)
	machine, err := apple2.CreateAppleFromModel(*model, config, nil)
	if err != nil {
		log.Fatal(err)
	}
	machine.Init()
	if *work == "" {
		song := readTrack("Copper Kite", "", *payloadPath, *widthsPath)
		loaded(machine, *slot, song)
		verifyPlayback(machine, song, false)
		return
	}

	titles := []string{"Copper Kite", "Night Signal", "Velvet Rain", demoTitle}[:*tracks]
	songs := make([]track, len(titles))
	for i, title := range titles {
		dir := filepath.Join(*work, strings.ToLower(strings.ReplaceAll(title, " ", "-")))
		songs[i] = readTrack(title, dir, filepath.Join(dir, "player.bin"), filepath.Join(dir, "widths.bin"))
	}
	keys := &keyboard{}
	machine.SetKeyboardProvider(keys)
	// All forward and reverse transitions, including both wraps, use
	// the normal keyboard and Disk II paths. The first load is a cold boot.
	const left, right = 0x08, 0x15
	for visit := 0; visit <= 2*len(songs); visit++ {
		index, key := 0, byte(0)
		if visit > 0 && visit <= len(songs) {
			index, key = visit%len(songs), right
		} else if visit > len(songs) {
			index, key = (2*len(songs)-visit)%len(songs), left
		}
		song := songs[index]
		if key != 0 {
			keys.pending = key
			keys.acknowledged = false
			waitPC(machine, loaderEntry, 2_000_000)
			// Press another arrow while the disk is seeking. Startup must
			// consume this stale input so the selected song can play.
			keys.pending = left
			keys.acknowledged = false
		}
		loaded(machine, *slot, song)
		if machine.Peek(selectedSong) != byte(index) {
			log.Fatalf("expected selected song %d (%s), got %d", index, song.title, machine.Peek(selectedSong))
		}
		verifyMix(machine, song.title)
		waitForSilence := song.title == demoTitle && key == left
		verifyPlayback(machine, song, waitForSilence)
		if key != 0 && (keys.pending != 0 || !keys.acknowledged) {
			log.Fatalf("selection key did not clear for %s", song.title)
		}
		unrelatedKey(machine, keys, byte(index), waitForSilence)
	}
	fmt.Printf("%s slot %d: all %d items, %d arrow transitions, both wraps and ignored keys passed\n", *model, *slot, len(songs), 2*len(songs))
}
