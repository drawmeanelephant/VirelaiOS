package main

import (
	"strings"
	"testing"
)

func TestArgvMode(t *testing.T) {
	for _, row := range []struct {
		args  []string
		child bool
	}{
		{nil, false},
		{[]string{"SVFIX.ELF"}, false},
		{[]string{"SVFIXCH.ELF", "child"}, true},
		{[]string{"SVFIXNV.ELF", "child"}, true},
		{[]string{"child"}, false},
	} {
		if got := childMode(row.args); got != row.child {
			t.Fatal(row.args, got)
		}
	}
}

func TestUncooperativeMode(t *testing.T) {
	for _, row := range []struct {
		args []string
		mode string
		ok   bool
	}{
		{nil, "", false},
		{[]string{"SVFIXMEM.ELF"}, "", false},
		{[]string{"SVFIXMEM.ELF", "memhog"}, "memhog", true},
		{[]string{"SVFIXCPU.ELF", "cpuburn"}, "cpuburn", true},
		{[]string{"SVFIXMEM.ELF", "memhog", "__virelai_limit_v1:mem=768,cpu=0"}, "memhog", true},
		{[]string{"SVFIX.ELF", "child"}, "", false},
	} {
		mode, ok := uncooperativeMode(row.args)
		if mode != row.mode || ok != row.ok {
			t.Fatal(row.args, mode, ok)
		}
	}
}

func TestUncooperativeFillLineExceedsTailCap(t *testing.T) {
	for _, mode := range []string{"memhog", "cpuburn"} {
		line := uncooperativeFillLine(mode)
		if len(line) <= 512 || !strings.Contains(line, "fill-start") ||
			!strings.HasSuffix(line, "fill-end") || strings.Contains(line, "__virelai_limit_v1") {
			t.Fatalf("bad fill line for %s: len=%d", mode, len(line))
		}
	}
}
