// browse.go is the pure half of GOVIEW's folder browsing (#3994): which
// directory rows count as image siblings, the stable order they keep, the
// wrap arithmetic next/previous uses, and the aspect-fit geometry. Nothing
// here opens a file or talks to the kernel; main.go owns those seams so the
// ordering and edge cases are host-testable.
package main

import (
	"sort"
	"strings"
)

// siblingEntry is the one directory fact the planner needs. main adapts
// vi.DirItem into it so this file stays free of the syscall package.
type siblingEntry struct {
	Name  string
	IsDir bool
}

// siblingExclusion is one row the sibling list refused, with the reason in
// the vocabulary the receipt prints. Directories are not exclusions: the
// list is a file list by construction, and naming every folder would bury
// the two facts the user can act on — a malformed row and a non-image file.
type siblingExclusion struct {
	Name   string
	Reason string
}

// siblingPlan is the ordered image list for one opened file. Index is -1
// when the opened name is not itself in the list (a dropped payload has no
// folder entry; a malformed row never joins).
type siblingPlan struct {
	Names      []string
	Index      int
	Exclusions []siblingExclusion
}

// imageSiblingName reports whether name's extension names a format GOVIEW
// can route through decodeForView — including SVG, whose header deliberately
// keeps the ??? display tag, and the MOV/MP4 family the video stepper owns.
// The extension is only admission to the browse list: the decode still
// sniffs bytes, so a lying or malformed file is excluded when it is met.
func imageSiblingName(name string) bool {
	i := strings.LastIndexByte(name, '.')
	if i <= 0 || i == len(name)-1 {
		return false
	}
	switch strings.ToLower(name[i+1:]) {
	case "qoi", "png", "jpg", "jpeg", "gif", "svg", "mov", "mp4", "m4v":
		return true
	}
	return false
}

// malformedSiblingName names the rows that cannot be safe file siblings at
// all. The kernel's wire format should never produce them; treating one as
// a path component would let a corrupt listing smuggle a separator into a
// child path.
func malformedSiblingName(name string) bool {
	return name == "" || strings.IndexByte(name, '/') >= 0
}

// siblingOrderLess is the stable order: ASCII case-folded first so case
// variants sort together, then the original bytes so equally folding names
// still have one deterministic order independent of the host filesystem's
// enumeration order.
func siblingOrderLess(a, b string) bool {
	fa, fb := foldASCII(a), foldASCII(b)
	if fa != fb {
		return fa < fb
	}
	return a < b
}

func foldASCII(s string) string {
	b := []byte(s)
	for i, c := range b {
		if c >= 'A' && c <= 'Z' {
			b[i] = c + ('a' - 'A')
		}
	}
	return string(b)
}

// planSiblings filters rows into the ordered image sibling list. Rows are
// sorted after filtering, never trusted in directory order; a host share
// owes no ordering contract. Non-image files and malformed rows are returned
// in the same stable order so their receipt is deterministic too.
func planSiblings(rows []siblingEntry, current string) siblingPlan {
	var out siblingPlan
	out.Index = -1
	for _, row := range rows {
		if row.IsDir {
			continue
		}
		if malformedSiblingName(row.Name) {
			out.Exclusions = append(out.Exclusions, siblingExclusion{Name: row.Name, Reason: "malformed"})
			continue
		}
		if !imageSiblingName(row.Name) {
			out.Exclusions = append(out.Exclusions, siblingExclusion{Name: row.Name, Reason: "non-image"})
			continue
		}
		out.Names = append(out.Names, row.Name)
	}
	sort.SliceStable(out.Names, func(i, j int) bool {
		return siblingOrderLess(out.Names[i], out.Names[j])
	})
	sort.SliceStable(out.Exclusions, func(i, j int) bool {
		return siblingOrderLess(out.Exclusions[i].Name, out.Exclusions[j].Name)
	})
	for i, name := range out.Names {
		if name == current {
			out.Index = i
			break
		}
	}
	return out
}

// stepSiblingIndex is the explicit wrap rule: next/previous always wrap at
// either end. wrapped reports whether this step crossed an end, so the
// receipt can say the behavior instead of leaving it implicit.
func stepSiblingIndex(cur, dir, n int) (next int, wrapped bool) {
	if n < 1 || cur < 0 || cur >= n || dir == 0 {
		return cur, false
	}
	step := dir
	if step > 1 {
		step = 1
	}
	if step < -1 {
		step = -1
	}
	next = (cur + step + n) % n
	if n == 1 {
		wrapped = true
	} else if step > 0 {
		wrapped = next < cur
	} else {
		wrapped = next > cur
	}
	return next, wrapped
}

// joinPath joins one directory entry to its parent without a path package
// (filepath would learn POSIX host rules this kernel path space does not
// have).
func joinPath(dir, name string) string {
	if dir == "" {
		return name
	}
	if strings.HasSuffix(dir, "/") {
		return dir + name
	}
	return dir + "/" + name
}

// listDirCanon translates the kernel path GOVIEW opens (/host/...) into
// vi.ListDirAt's canonical share spelling (/...). USB volume roots already
// share the two spellings; other roots pass through and ListDirAt names
// whatever it cannot serve.
func listDirCanon(dir string) string {
	if dir == "/host" {
		return "/"
	}
	if strings.HasPrefix(dir, "/host/") {
		return strings.TrimPrefix(dir, "/host")
	}
	return dir
}

// exclusionAccount renders exclusions for the sibling receipt. The first
// three names are explicit; beyond that the bounded `+N` says how many more
// the same stable order holds. Three keeps the line atomic on serial while
// still naming every exclusion in the small folders this feature is for.
func exclusionAccount(xs []siblingExclusion) string {
	if len(xs) == 0 {
		return ""
	}
	limit := len(xs)
	truncated := 0
	if limit > 3 {
		truncated = limit - 3
		limit = 3
	}
	parts := make([]string, 0, limit+1)
	for i := 0; i < limit; i++ {
		name := xs[i].Name
		if name == "" {
			name = "(empty)"
		}
		parts = append(parts, name+"("+xs[i].Reason+")")
	}
	if truncated > 0 {
		parts = append(parts, "+"+u32s(uint32(truncated)))
	}
	return strings.Join(parts, ",")
}

// fitSize is fit-to-window geometry: the largest integer-pixel rectangle
// inside vp that preserves the image's aspect. Unlike the numeric zoom
// table this is not quantized to a percent and may upscale or downscale to
// the viewport exactly; either zero dimension means there is nothing to fit.
func fitSize(iw, ih, vpW, vpH uint32) winSize {
	if iw == 0 || ih == 0 || vpW == 0 || vpH == 0 {
		return winSize{}
	}
	if uint64(vpW)*uint64(ih) <= uint64(vpH)*uint64(iw) {
		dw := vpW
		dh := uint64(vpW) * uint64(ih) / uint64(iw)
		if dh == 0 {
			dh = 1
		}
		if dh > uint64(vpH) {
			dh = uint64(vpH)
		}
		return winSize{dw, uint32(dh)}
	}
	dh := vpH
	dw := uint64(vpH) * uint64(iw) / uint64(ih)
	if dw == 0 {
		dw = 1
	}
	if dw > uint64(vpW) {
		dw = uint64(vpW)
	}
	return winSize{uint32(dw), dh}
}

// composeTitleMode is composeTitle with the mode explicit: fit is not a
// percent, so the title must never imply one.
func composeTitleMode(name string, iw, ih uint32, f format, z uint32, fit bool) string {
	if !fit {
		return composeTitle(name, iw, ih, f, z)
	}
	if name == "" {
		return "(no image)"
	}
	return name + " " + u32s(iw) + "x" + u32s(ih) + " " + f.tag() + " fit"
}
