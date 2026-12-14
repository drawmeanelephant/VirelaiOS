package main

import (
	"virelai/flintstore"
	"virelai/vi"
)

// A fork's initial HEAD belongs to the origin stream's manifest log.
func headManifest(fs FS, root string, idx *StoreIndex, stream, head string) (*Manifest, error) {
	changes, err := LoadAllStreamChanges(fs, root, idx)
	if err != nil {
		return nil, err
	}
	for _, c := range changes {
		if c.ID == head {
			stream = c.Stream
			break
		}
	}
	return FindManifest(fs, root, stream, head)
}

func reviewInventory(fs FS, root string, idx *StoreIndex, ws *Workspace) ([]string, error) {
	st := idx.StreamsByID[ws.Stream]
	if st == nil {
		return nil, refuse("stream_missing", ws.Stream)
	}
	var old []ManifestFile
	if st.Head != nil {
		m, err := headManifest(fs, root, idx, st.ID, *st.Head)
		if err != nil {
			return nil, err
		}
		if m == nil {
			return nil, refuse("manifest_torn", *st.Head)
		}
		old = m.Files
	}
	current, err := flintstore.InspectInventory(fs, root, ws.Src)
	if err != nil {
		return nil, err
	}

	// Both inventories are sorted by path. Keep file changes separate from
	// staged atom operations, even when they describe the same file.
	var lines []string
	for len(old) > 0 || len(current) > 0 {
		switch {
		case len(old) == 0 || len(current) > 0 && current[0].Path < old[0].Path:
			lines = append(lines, "add "+current[0].Path)
			current = current[1:]
		case len(current) == 0 || old[0].Path < current[0].Path:
			lines = append(lines, "delete "+old[0].Path)
			old = old[1:]
		default:
			if !ManifestFilesEqual(old[:1], current[:1]) {
				lines = append(lines, "modify "+current[0].Path)
			}
			old, current = old[1:], current[1:]
		}
	}
	return lines, nil
}

func printInventory(lines []string) {
	const limit = 64
	for i, line := range lines {
		if i == limit {
			consoleFn("flint: inventory … +" + vi.Itoa64(int64(len(lines)-limit)))
			break
		}
		consoleFn("flint: inventory " + line)
	}
}
