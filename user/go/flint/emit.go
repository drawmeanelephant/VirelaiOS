package main

import (
	"bytes"
	"encoding/hex"
	"strings"

	"virelai/flint/parser"
)

// Materialization (M215a): the reverse direction of `flint add`. A target
// Atom table names the bodies that rebuild each source file — either a file
// body blob found verbatim under the file's Atom-hash tuple, or a canonical
// synthesis from the per-Atom bodies. The two call sites are
// `flint checkout` (a stream head's replayed table) and `flint merge` (the
// merged table); both share the `src_behind` guard shape from atoms.go.

// sameAtomIdentities reports whether a fresh parse of a file's bytes
// yields exactly the Atom set `atoms`, ignoring spans (byte offsets are a
// working-table property; a materialized layout may legitimately differ).
func sameAtomIdentities(decls []parser.Atom, atoms []StoredAtom) bool {
	if len(decls) != len(atoms) {
		return false
	}
	type ident struct {
		kind, name, hash, sighash string
	}
	got := make(map[ident]int, len(decls))
	for _, d := range decls {
		got[ident{d.Kind, d.Name, hex.EncodeToString(d.Hash[:]), hex.EncodeToString(d.SigHash[:])}]++
	}
	for _, a := range atoms {
		k := ident{a.Kind, a.Name, a.Hash, a.SigHash}
		got[k]--
		if got[k] < 0 {
			return false
		}
	}
	return true
}

// parseFileAtoms parses file bytes under the workspace-relative name rel.
// Any parse failure becomes `src_behind <rel>`: a destination that does not
// even parse is a diverged working copy, never something to clobber.
func parseFileAtoms(rel string, src []byte) ([]parser.Atom, error) {
	p, ok := parser.ForPath(rel)
	if !ok {
		return nil, refuse("src_behind", rel)
	}
	decls, err := p.Parse(rel, src)
	if err != nil {
		return nil, refuse("src_behind", rel)
	}
	return decls, nil
}

// safeDestPath joins a stored relative file name onto a destination
// directory, refusing traversal (`path_unsafe <rel>`).
func safeDestPath(destDir, rel string) (string, error) {
	if rel == "" || strings.HasPrefix(rel, "/") || strings.HasPrefix(rel, "~") ||
		rel == ".." || strings.HasPrefix(rel, "../") ||
		strings.Contains(rel, "/../") || strings.HasSuffix(rel, "/..") {
		return "", refuse("path_unsafe", rel)
	}
	return cleanMemPath(destDir + "/" + rel), nil
}

// verifyFileBody checks that blob bytes re-parse to exactly the expected
// Atom set; a stored body that fails is `body_corrupt`, never trusted on
// its name alone.
func verifyFileBody(rel string, body []byte, atoms []StoredAtom) error {
	p, ok := parser.ForPath(rel)
	if !ok {
		return refuse("body_corrupt", rel)
	}
	decls, err := p.Parse(rel, body)
	if err != nil {
		return refuse("body_corrupt", rel)
	}
	if !sameAtomIdentities(decls, atoms) {
		return refuse("body_corrupt", rel)
	}
	return nil
}

// readAtomBody reads the M215b name-aware body first, then the M215a
// hash-only key as a compatibility fallback for pre-rename stores.
func readAtomBody(fs FS, root string, a StoredAtom) ([]byte, error) {
	return readAtomBodyWithOverlay(fs, root, a, nil)
}

func readAtomBodyWithOverlay(fs FS, root string, a StoredAtom, staged map[string][]byte) ([]byte, error) {
	key, err := atomBodyKey(a)
	if err != nil {
		return nil, err
	}
	for _, key := range []string{key, a.Hash} {
		body, err := readBlob(fs, root, key)
		if err != nil || body != nil {
			return body, err
		}
		if body, ok := staged[key]; ok {
			return body, nil
		}
	}
	return nil, nil
}

// emitCanonicalFile rebuilds a source file from the mandatory Atom lane.
func emitCanonicalFile(fs FS, root, rel string, atoms []StoredAtom) ([]byte, error) {
	return emitCanonicalFileWithBodySource(rel, atoms, func(a StoredAtom) ([]byte, error) {
		return readAtomBody(fs, root, a)
	})
}

func goKeyword(kind string) string {
	switch kind {
	case "var":
		return "var "
	case "type", "type_alias", "struct", "interface":
		return "type "
	}
	return ""
}

type emissionSpec struct {
	atoms      []StoredAtom
	body       []byte
	constIndex int // -1 for an explicit const spec
	start, end uint32
}

func (s *emissionSpec) writeTo(out *bytes.Buffer) {
	s.start = uint32(out.Len())
	out.WriteString(strings.TrimRight(string(s.body), "\n"))
	s.end = uint32(out.Len())
	out.WriteByte('\n')
}

// goConstGroupStarts recovers the boundaries constrained by implicit iota
// indices. Raw spans carry only spec text, so explicit specs outside those
// groups are emitted on their own.
func goConstGroupStarts(rel string, specs []emissionSpec) ([]int, error) {
	starts := make([]int, len(specs))
	runStart, lastImplicit := 0, -1
	for i := range specs {
		starts[i] = i
		spec := &specs[i]
		a := spec.atoms[0]
		if a.Kind != "const" {
			runStart, lastImplicit = i+1, -1
			continue
		}
		index, ok := parser.MatchGoConstSpec(spec.body, a.Name, a.Hash, a.SigHash, i-runStart)
		if !ok {
			return nil, refuse("body_mismatch", rel)
		}
		spec.constIndex = index
		if index < 0 {
			continue
		}
		start := i - index
		if lastImplicit >= start && starts[lastImplicit] != start {
			return nil, refuse("body_mismatch", rel)
		}
		for j := max(start, lastImplicit+1); j <= i; j++ {
			starts[j] = start
		}
		lastImplicit = i
	}
	return starts, nil
}

// emitCanonicalFileWithBodySource is the validation core shared by local
// materialization and sync pre-publication proofs. The source follows the
// same v2-then-v1 key posture as readAtomBody; callers decide whether it is
// backed by the committed local lane, staged fetch bytes, or remote bytes.
func emitCanonicalFileWithBodySource(rel string, atoms []StoredAtom, source func(StoredAtom) ([]byte, error)) ([]byte, error) {
	p, ok := parser.ForPath(rel)
	if !ok {
		return nil, refuse("body_mismatch", rel)
	}
	goFile := p.Language() == "go"
	var header string
	if goFile && len(atoms) > 0 {
		pkg, _, _ := strings.Cut(atoms[0].Name, ".")
		header = "package " + pkg + "\n\n"
	}

	// Equal spans are one declaration, but every Atom key supplies a body
	// that must be checked before it can enter a first-write-wins lane.
	bySpan := map[Span]int{}
	var specs []emissionSpec
	for _, a := range atoms {
		if i, ok := bySpan[a.Span]; ok {
			specs[i].atoms = append(specs[i].atoms, a)
			continue
		}
		body, err := requiredAtomBody(rel, a, source)
		if err != nil {
			return nil, err
		}
		bySpan[a.Span] = len(specs)
		specs = append(specs, emissionSpec{atoms: []StoredAtom{a}, body: body})
	}
	var starts []int
	if goFile {
		var err error
		starts, err = goConstGroupStarts(rel, specs)
		if err != nil {
			return nil, err
		}
	}

	var out bytes.Buffer
	out.WriteString(header)
	for i := 0; i < len(specs); {
		spec := &specs[i]
		if i != 0 {
			out.WriteByte('\n')
		}
		if goFile && spec.atoms[0].Kind == "const" {
			out.WriteString("const (\n")
			start := i
			for {
				specs[i].writeTo(&out)
				i++
				if i == len(specs) || starts[i] != start {
					break
				}
			}
			out.WriteString(")\n")
			continue
		}
		if goFile {
			out.WriteString(goKeyword(spec.atoms[0].Kind))
		}
		spec.writeTo(&out)
		i++
	}
	content := out.Bytes()
	parsed, err := p.Parse(rel, content)
	if err != nil {
		return nil, refuse("body_mismatch", rel)
	}
	for _, spec := range specs {
		// Check the identities supplied by these exact bytes. Comparing
		// only the file-wide set would accept bodies swapped between keys.
		n := 0
		for n < len(parsed) && parsed[n].Start < spec.end {
			if parsed[n].Start < spec.start || parsed[n].End > spec.end {
				return nil, refuse("body_mismatch", rel)
			}
			n++
		}
		if !sameAtomIdentities(parsed[:n], spec.atoms) {
			return nil, refuse("body_mismatch", rel)
		}
		parsed = parsed[n:]
		for _, a := range spec.atoms[1:] {
			body, err := requiredAtomBody(rel, a, source)
			if err != nil {
				return nil, err
			}
			if bytes.Equal(body, spec.body) {
				continue // the full-file parse already proved these bytes
			}
			if goFile && a.Kind == "const" {
				index, ok := parser.MatchGoConstSpec(body, a.Name, a.Hash, a.SigHash, spec.constIndex)
				if !ok || index != spec.constIndex {
					return nil, refuse("body_mismatch", rel)
				}
				continue
			}
			keyword := ""
			if goFile {
				keyword = goKeyword(a.Kind)
			}
			if verifyFileBody(rel, []byte(header+keyword+string(body)+"\n"), spec.atoms) != nil {
				return nil, refuse("body_mismatch", rel)
			}
		}
	}
	if len(parsed) != 0 {
		return nil, refuse("body_mismatch", rel)
	}
	return content, nil
}

func requiredAtomBody(rel string, a StoredAtom, source func(StoredAtom) ([]byte, error)) ([]byte, error) {
	body, err := source(a)
	if err == nil && body == nil {
		err = refuse("body_missing", rel+" "+a.Name)
	}
	return body, err
}

// planFileMaterialization prefers a verified exact representation. The
// mandatory Atom lane supplies the source when neither replica is usable.
func planFileMaterialization(fs FS, root, rel string, atoms []StoredAtom) ([]byte, error) {
	key, err := fileBlobKey(rel, atoms)
	if err != nil {
		return nil, err
	}
	body, readErr := readBlob(fs, root, key)
	if readErr == nil && body != nil && verifyFileBody(rel, body, atoms) == nil {
		return body, nil
	}
	legacyKey, err := fileBlobKeyV1(rel, atoms)
	if err != nil {
		return nil, err
	}
	if legacy, err := readBlob(fs, root, legacyKey); err == nil && legacy != nil && verifyFileBody(rel, legacy, atoms) == nil {
		return legacy, nil
	}
	content, err := emitCanonicalFile(fs, root, rel, atoms)
	if err != nil {
		return nil, err
	}
	if readErr == nil && body == nil {
		// Caching the verified synthesis is optional too.
		_ = storeBlob(fs, root, key, content)
	}
	return content, nil
}

// srcBehindCheck enforces the materialization guard shared with atoms.go's
// `src_behind <file>`: a destination file that exists must hold either the
// target Atom set (already materialized) or the allowed base set (the clean
// pre-write working copy). Anything else is a user edit the emitter must
// not clobber. `base` is nil for checkout, where only the target is valid.
func srcBehindCheck(fs FS, dest, rel string, target, base []StoredAtom) error {
	if !fs.Exists(dest) {
		if len(base) > 0 {
			// Tracked file deleted from the working copy: diverged.
			return refuse("src_behind", rel)
		}
		return nil
	}
	disk, err := fs.ReadFile(dest, MaxFileReadBytes)
	if err != nil {
		return err
	}
	decls, err := parseFileAtoms(rel, disk)
	if err != nil {
		return err
	}
	if sameAtomIdentities(decls, target) {
		return nil
	}
	if base != nil && sameAtomIdentities(decls, base) {
		return nil
	}
	return refuse("src_behind", rel)
}

// filePlan is one materialization decision: the destination, the bytes to
// write (nil to remove), or a no-op when the destination already holds the
// target bytes.
type filePlan struct {
	dest    string
	content []byte
	remove  bool
	skip    bool
}

// planMaterialization resolves every target file under destDir and checks
// the src_behind guard against `baseByFile` (nil for checkout, the
// pre-merge table for merge) — without writing any source file. It may
// still store canonical file bodies under blobs/<key>: content-addressed
// writes that are harmless even if a later step refuses. All named refusals
// (`path_unsafe`, `src_behind`, `body_missing`, `body_corrupt`,
// `body_mismatch`) happen here, before the caller mutates history.
func planMaterialization(fs FS, root, destDir string, byFile map[string][]StoredAtom, files []string, baseByFile map[string][]StoredAtom) ([]filePlan, error) {
	plans := make([]filePlan, 0, len(files))
	for _, rel := range files {
		target := byFile[rel]
		base := baseByFile[rel]
		dest, err := safeDestPath(destDir, rel)
		if err != nil {
			return nil, err
		}
		p := filePlan{dest: dest}
		if len(target) == 0 {
			// The merged table drops this file: remove it when the working
			// copy is still the clean base.
			if err := srcBehindCheck(fs, dest, rel, nil, base); err != nil {
				return nil, err
			}
			p.remove = fs.Exists(dest)
			plans = append(plans, p)
			continue
		}
		content, err := planFileMaterialization(fs, root, rel, target)
		if err != nil {
			return nil, err
		}
		if fs.Exists(dest) {
			disk, err := fs.ReadFile(dest, MaxFileReadBytes)
			if err != nil {
				return nil, err
			}
			if bytes.Equal(disk, content) {
				p.skip = true
				plans = append(plans, p)
				continue
			}
		}
		if err := srcBehindCheck(fs, dest, rel, target, base); err != nil {
			return nil, err
		}
		p.content = content
		plans = append(plans, p)
	}
	return plans, nil
}

// execMaterialization applies a checked plan set and returns the number of
// files materialized.
func execMaterialization(fs FS, plans []filePlan) (int, error) {
	written := 0
	for _, p := range plans {
		switch {
		case p.skip:
			written++
		case p.remove:
			if err := fs.Remove(p.dest); err != nil {
				return 0, err
			}
			written++
		default:
			dir := p.dest[:strings.LastIndexByte(p.dest, '/')]
			if err := ensureDirAll(fs, dir); err != nil {
				return 0, err
			}
			if err := fs.WriteFileSafe(p.dest, p.content); err != nil {
				return 0, err
			}
			written++
		}
	}
	return written, nil
}

// materializeFiles plans and emits every target file under destDir in one
// step — the checkout path, where nothing else mutates history.
func materializeFiles(fs FS, root, destDir string, byFile map[string][]StoredAtom, files []string, baseByFile map[string][]StoredAtom) (int, error) {
	plans, err := planMaterialization(fs, root, destDir, byFile, files, baseByFile)
	if err != nil {
		return 0, err
	}
	return execMaterialization(fs, plans)
}
