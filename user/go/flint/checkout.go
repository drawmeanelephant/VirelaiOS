package main

import (
	"bytes"
	"strings"

	"virelai/vi"
)

// validateCheckoutPathSafety rejects existing non-directory or unsupported
// link-like prefix components before any write. Manifest paths are already
// lexically contained; this check closes the filesystem-level escape where a
// preexisting symlink in the destination would otherwise redirect a nested
// write outside it.
func validateCheckoutPathSafety(fs FS, dest, rel string) error {
	check := func(parent, name string) (string, bool, error) {
		if !fs.Exists(parent) {
			return "", false, nil
		}
		entries, err := fs.List(parent)
		if err != nil {
			return "", false, err
		}
		for _, e := range entries {
			if e.Name != name {
				continue
			}
			if !e.IsDir {
				return "", false, refuse("path_unsafe", rel)
			}
			return parent + "/" + name, true, nil
		}
		return "", false, nil
	}

	cur := "/host"
	rest := strings.TrimPrefix(dest, "/host/")
	if dest == "/host" {
		rest = ""
	}
	if dest != "/host" && !strings.HasPrefix(dest, "/host/") {
		return refuse("path_unsafe", dest)
	}
	missing := false
	if rest != "" {
		for _, part := range strings.Split(rest, "/") {
			if missing {
				break
			}
			next, found, err := check(cur, part)
			if err != nil {
				return err
			}
			if !found {
				missing = true
				break
			}
			cur = next
		}
	}
	if missing {
		return nil
	}
	parts := strings.Split(rel, "/")
	for _, part := range parts[:len(parts)-1] {
		if !fs.Exists(cur) {
			return nil
		}
		next, found, err := check(cur, part)
		if err != nil {
			return err
		}
		if !found {
			return nil
		}
		cur = next
	}
	if fs.Exists(cur) {
		entries, err := fs.List(cur)
		if err != nil {
			return err
		}
		for _, e := range entries {
			if e.Name == parts[len(parts)-1] && (e.Unsupported || e.IsDir) {
				return refuse("path_unsafe", rel)
			}
		}
	}
	return nil
}

// materializeManifestCheckout materializes a rev-4 signed inventory. Every
// row is read and authenticated before the first destination write, so a
// missing or corrupt blob cannot leave a partial tree.
func materializeManifestCheckout(fs FS, root, dest string, m *Manifest) (int, error) {
	root = cleanMemPath(root)
	dest = cleanMemPath(dest)
	if dest == root || strings.HasPrefix(dest, root+"/") {
		return 0, refuse("path_unsafe", dest)
	}
	type plannedWrite struct {
		rel  string
		abs  string
		body []byte
	}
	plans := make([]plannedWrite, 0, len(m.Files))
	written := 0
	for _, f := range m.Files {
		if f.Blob == nil {
			return 0, refuse("blob_missing", f.Path)
		}
		body, err := ReadContentBlob(fs, root, *f.Blob)
		if err != nil {
			if refusalIs(err, "blob_missing") {
				return 0, refuse("blob_missing", f.Path)
			}
			return 0, refuse("blob_malformed", f.Path)
		}
		if uint64(len(body)) != f.Bytes {
			return 0, refuse("blob_malformed", f.Path)
		}
		abs, err := safeDestPath(dest, f.Path)
		if err != nil {
			return 0, err
		}
		if err := validateCheckoutPathSafety(fs, dest, f.Path); err != nil {
			return 0, err
		}
		if fs.Exists(abs) {
			existing, err := fs.ReadFile(abs, MaxFileReadBytes)
			if err != nil || !bytes.Equal(existing, body) {
				return 0, refuse("src_behind", f.Path)
			}
			continue
		}
		plans = append(plans, plannedWrite{rel: f.Path, abs: abs, body: body})
	}
	for _, plan := range plans {
		if i := strings.LastIndexByte(plan.abs, '/'); i > 0 {
			if err := ensureDirAll(fs, plan.abs[:i]); err != nil {
				return written, err
			}
		}
		if err := fs.WriteFileSafe(plan.abs, plan.body); err != nil {
			return written, err
		}
		written++
	}
	return written, nil
}

// cmdCheckout implements `flint checkout --stream=<name> [--dir=<dir>]` —
// M215a. It replays the named Stream's head into an Atom table
// (ReplayStreamAtoms) and materializes every file the table represents
// under the destination directory: a file body blob when the version is
// stored verbatim, otherwise the canonical synthesis from per-Atom bodies.
// A stream committed before the content lane existed refuses `body_missing`
// by name rather than writing empty files. An existing destination file is
// guarded by `src_behind`: it must already carry the target Atoms, anything
// else is a diverged working copy.
func cmdCheckout(fs FS, root string, args []string) error {
	var streamName, dirFlag string
	for _, a := range args {
		switch {
		case strings.HasPrefix(a, "--stream="):
			streamName = a[len("--stream="):]
		case strings.HasPrefix(a, "--dir="):
			dirFlag = cleanMemPath(a[len("--dir="):])
		default:
			return refuse("usage", "")
		}
	}
	if streamName == "" {
		return refuse("usage", "")
	}

	idx, err := LoadStoreIndex(fs, root)
	if err != nil {
		return err
	}
	st, ok := idx.StreamsByName[streamName]
	if !ok {
		return refuse("stream_missing", streamName)
	}

	dest := dirFlag
	if dest == "" {
		// Default destination: the source directory of the workspace bound
		// to this stream, when exactly one exists.
		var bound *Workspace
		for _, w := range idx.Workspaces {
			if w.Stream == st.ID {
				if bound != nil {
					return refuse("ws_ambiguous", "")
				}
				bound = w
			}
		}
		if bound == nil {
			return refuse("usage", "")
		}
		dest = bound.Src
	}

	// A rev-4 head carries a signed complete inventory. The manifest log is
	// keyed by the stream the head Change was signed for; a bare fork's first
	// head therefore resolves through its origin stream. Authenticate that
	// binding first; only pre-manifest history falls through to the legacy
	// Atom-body materializer and its body_missing refusals.
	allChanges, err := LoadAllStreamChanges(fs, root, idx)
	if err != nil {
		return err
	}
	if st.Head != nil {
		var bound *Change
		for i := range allChanges {
			if allChanges[i].ID == *st.Head {
				bound = &allChanges[i]
				break
			}
		}
		if bound == nil {
			return refuse("change_missing", *st.Head)
		}
		manifest, err := FindManifest(fs, root, bound.Stream, *st.Head)
		if err != nil {
			return err
		}
		if manifest != nil {
			if manifest.Stream != bound.Stream || manifest.Change != *st.Head {
				return refuse("manifest_torn", *st.Head)
			}
			changeOK, err := VerifyChange(bound)
			if err != nil || !changeOK || bound.Author != manifest.Author || !VerifyManifestSig(manifest) {
				return refuse("sig_invalid", *st.Head)
			}
			written, err := materializeManifestCheckout(fs, root, dest, manifest)
			if err != nil {
				return err
			}
			consoleFn("flint: checkout ok stream=" + streamName +
				" files=" + vi.Itoa64(int64(written)))
			return nil
		}
	}

	atoms, _, err := ReplayStreamAtoms(st.Head, allChanges)
	if err != nil {
		return err
	}
	if len(atoms) > MaxAtoms {
		return refuse("store_too_large", "atoms")
	}
	for _, a := range atoms {
		if a.Span.File == "" {
			return refuse("atom_malformed", a.ID)
		}
	}

	byFile, files := groupAtomsByFile(atoms)
	written, err := materializeFiles(fs, root, dest, byFile, files, nil)
	if err != nil {
		return err
	}
	consoleFn("flint: checkout ok stream=" + streamName +
		" files=" + vi.Itoa64(int64(written)))
	return nil
}
