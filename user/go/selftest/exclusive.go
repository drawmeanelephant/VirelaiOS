package main

import (
	"strings"

	"virelai/vi"
)

// Run only in a fresh fixture. Leave the winner in place as crash residue.
func exclusiveProbe(root string) bool {
	dir := root + "STAGE"
	for i := 0; i < 7; i++ {
		h, rc := vi.FileOpen(dir, vi.ModeWrite|vi.ModeCreate|vi.ModeDir)
		if rc < 0 {
			vi.ConsoleLine("exclusive: mkdir " + root + vi.Itoa64(rc))
			return false
		}
		vi.FileClose(uint32(h))
		if i < 6 {
			dir += "/" + strings.Repeat("d", 40)
		}
	}
	if _, rc := vi.FileCreateExclusive(dir); rc != vi.ErrFileExists {
		vi.ConsoleLine("exclusive: directory " + vi.Itoa64(rc))
		return false
	}
	path := dir + "/" + strings.Repeat("s", 511-len(dir))
	if _, rc := vi.FileCreateExclusive(path + "x"); rc >= 0 {
		return false
	}
	start := make(chan struct{})
	results := make(chan int64, 2)
	for i := 0; i < 2; i++ {
		go func() {
			<-start
			_, rc := vi.FileCreateExclusive(path)
			results <- rc
		}()
	}
	close(start)
	h, loser := <-results, <-results
	if h < 0 {
		h, loser = loser, h
	}
	if h < 0 || loser != vi.ErrFileExists {
		vi.ConsoleLine("exclusive: race " + root + vi.Itoa64(h) + " " + vi.Itoa64(loser))
		return false
	}
	const sentinel = "winner\x00\xfftail"
	n, rc := vi.FileWriteAll(uint32(h), []byte(sentinel))
	vi.FileClose(uint32(h))
	if rc < 0 || n != len(sentinel) {
		return false
	}
	for i := 0; i < 16; i++ {
		if _, rc := vi.FileCreateExclusive(path); rc != vi.ErrFileExists {
			vi.ConsoleLine("exclusive: residue " + vi.Itoa64(rc))
			return false
		}
	}
	got, rc := vi.ReadFileAll(path, len(sentinel)+1)
	if rc < 0 || string(got) != sentinel {
		vi.ConsoleLine("exclusive: bytes " + root + vi.Itoa64(rc))
		return false
	}
	vi.ConsoleLine("exclusive: " + root + " one winner, exact residue, depth 8 path 512")
	return true
}
