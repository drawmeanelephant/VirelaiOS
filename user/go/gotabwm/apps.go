package main

import "virelai/appcatalog"

type AppEntry = appcatalog.AppEntry

const (
	appsMaxArgv  = appcatalog.MaxArgv
	appsMaxBytes = appcatalog.MaxBytes
	appsMax      = appcatalog.Max
	appsPath     = appcatalog.Path
)

func parseAppsTXT(text string) []AppEntry { return appcatalog.Parse(text) }

// AppsSchemaVersion is the highest row version this build was written
// against. A row may declare a HIGHER version: its positional fields still
// launch and its unknown keys are ignored, but the decode receipt says so
// rather than pretending the row was fully understood.
const appsSchemaVersion = 2

// DecodeSummary is the honest report of one manifest read: how many rows
// decoded, the highest row version seen, and how many rows actually spoke
// each trailing key. A key with a zero count is a key no row in this
// manifest uses — stated, not hidden.
type DecodeSummary struct {
	Rows   int
	Schema int
	Argv   int
	Caps   int
	Opens  int
	// M124e: how many rows opted into the seat's primary selection.
	Sel int
	// #3357: how many rows named a staged-art icon.
	Icons int
}

// SummarizeApps is the pure report over a decoded catalog. Pure so the host
// test pins the receipt's numbers without a guest console.
func SummarizeApps(catalog []AppEntry) DecodeSummary {
	s := DecodeSummary{Rows: len(catalog)}
	for _, e := range catalog {
		if e.Version > s.Schema {
			s.Schema = e.Version
		}
		if len(e.Args) > 0 {
			s.Argv++
		}
		if len(e.Caps) > 0 {
			s.Caps++
		}
		if len(e.Opens) > 0 {
			s.Opens++
		}
		if e.Selection != "" {
			s.Sel++
		}
		if e.IconArt != "" {
			s.Icons++
		}
	}
	return s
}

// iconByBin is the lazily decoded bin -> icon= map the rail reads: one
// manifest decode for the seat session (the catalog is static per boot) —
// art.Load owns the raster half, so a bin with no row, or a raster the
// share does not carry, just paints nothing. Nil until the first caller;
// host tests stub readAppsFile and nil the map between runs.
var iconByBin map[string]string

func iconForBin(bin string) string {
	if iconByBin == nil {
		iconByBin = map[string]string{}
		if body, r := readAppsFile(appsPath, appsMaxBytes); r >= 0 && body != nil {
			for _, e := range parseAppsTXT(string(body)) {
				if e.IconArt != "" {
					iconByBin[e.Bin] = e.IconArt
				}
			}
		}
	}
	return iconByBin[bin]
}

func filterApps(catalog []AppEntry, q string) []int {
	var idx []int
	for i, e := range catalog {
		if q == "" || asciiContainsFold(e.Bin, q) || asciiContainsFold(e.Label, q) {
			idx = append(idx, i)
		}
	}
	return idx
}

func trimCR(s string) string {
	if len(s) > 0 && s[len(s)-1] == '\r' {
		return s[:len(s)-1]
	}
	return s
}

func trimSpace(s string) string {
	i, j := 0, len(s)
	for i < j && (s[i] == ' ' || s[i] == '\t') {
		i++
	}
	for j > i && (s[j-1] == ' ' || s[j-1] == '\t') {
		j--
	}
	return s[i:j]
}

func hasPrefix(s, p string) bool {
	return len(s) >= len(p) && s[:len(p)] == p
}

func splitPipe(s string) []string {
	n := 1
	for i := 0; i < len(s); i++ {
		if s[i] == '|' {
			n++
		}
	}
	out := make([]string, 0, n)
	start := 0
	for i := 0; i < len(s); i++ {
		if s[i] == '|' {
			out = append(out, s[start:i])
			start = i + 1
		}
	}
	return append(out, s[start:])
}

func asciiFold(c byte) byte {
	if c >= 'A' && c <= 'Z' {
		return c + ('a' - 'A')
	}
	return c
}

// asciiContainsFold is a substring search that folds A–Z only. HID type-in
// is lowercase ASCII. strings.ToLower pulls unicode case tables into the
// writable segment and pushes memsz%4096 past 1792, so mallocinit dies
// with "cannot allocate memory" (the GOEDIT / vsys clipboard wall).
func asciiContainsFold(s, q string) bool {
	if q == "" {
		return true
	}
	if len(q) > len(s) {
		return false
	}
	n := len(s) - len(q)
	for i := 0; i <= n; i++ {
		ok := true
		for j := 0; j < len(q); j++ {
			if asciiFold(s[i+j]) != asciiFold(q[j]) {
				ok = false
				break
			}
		}
		if ok {
			return true
		}
	}
	return false
}
