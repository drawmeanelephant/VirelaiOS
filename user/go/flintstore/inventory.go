package flintstore

import (
	"strings"
)

// CaptureInventory walks every regular file under srcAbs and stores each
// in-bounds file body in the rev-4 content lane. Unsupported non-regular
// entries and oversized files remain in the signed inventory as explicit
// null-blob rows rather than disappearing.
func CaptureInventory(fs FS, storeRoot, srcAbs string) ([]ManifestFile, error) {
	return walkInventory(fs, storeRoot, srcAbs, WriteContentBlob)
}

// InspectInventory computes the same rows as commit without publishing blobs.
func InspectInventory(fs FS, storeRoot, srcAbs string) ([]ManifestFile, error) {
	return walkInventory(fs, storeRoot, srcAbs, func(_ FS, _ string, body []byte) (string, error) {
		return BlobID(body), nil
	})
}

type inventoryBlob func(FS, string, []byte) (string, error)

func walkInventory(fs FS, storeRoot, srcAbs string, blob inventoryBlob) ([]ManifestFile, error) {
	storeRoot = CleanPath(storeRoot)
	srcAbs = CleanPath(srcAbs)
	files := []ManifestFile{}
	if err := walkInventoryDir(fs, storeRoot, srcAbs, "", &files, blob); err != nil {
		return nil, err
	}
	// Recursive directory order is not necessarily byte order across nested
	// paths (`a/b` sorts after `a.txt`), while the signed inventory contract
	// requires one deterministic path ordering.
	sortManifestFiles(files)
	return files, nil
}

func manifestMode(mode uint32) uint32 {
	mode &= 0o777
	if mode == 0 {
		return 644
	}
	// The rev-4 JSON examples carry permissions in conventional three-digit
	// octal spelling (644/755). JSON has no octal integer literal, so the
	// wire value is the decimal integer with those digits.
	return (((mode >> 6) & 7) * 100) + (((mode >> 3) & 7) * 10) + (mode & 7)
}

func inventoryExcluded(storeRoot, abs string) bool {
	abs = CleanPath(abs)
	return abs == storeRoot || strings.HasPrefix(abs, storeRoot+"/")
}

func walkInventoryDir(fs FS, storeRoot, dirAbs, rel string, out *[]ManifestFile, blob inventoryBlob) error {
	entries, err := fs.List(dirAbs)
	if err != nil {
		return err
	}
	for _, e := range entries {
		childAbs := dirAbs + "/" + e.Name
		childRel := e.Name
		if rel != "" {
			childRel = rel + "/" + e.Name
		}
		if inventoryExcluded(storeRoot, childAbs) {
			continue
		}
		if !validManifestPath(childRel) {
			return Refuse("manifest_torn", "path")
		}
		if e.IsDir {
			if err := walkInventoryDir(fs, storeRoot, childAbs, childRel, out, blob); err != nil {
				return err
			}
			continue
		}
		mode := manifestMode(e.Mode)
		if e.Unsupported {
			reason := ManifestReasonUnsupported
			*out = append(*out, ManifestFile{Path: childRel, Reason: &reason})
			continue
		}
		if e.Size > MaxBlobBytes {
			reason := ManifestReasonTooLarge
			*out = append(*out, ManifestFile{Path: childRel, Bytes: e.Size, Mode: mode, Reason: &reason})
			continue
		}
		body, err := fs.ReadFile(childAbs, MaxBlobBytes)
		if RefusalName(err) == "store_too_large" {
			size := e.Size
			if size <= MaxBlobBytes {
				size = MaxBlobBytes + 1
			}
			reason := ManifestReasonTooLarge
			*out = append(*out, ManifestFile{Path: childRel, Bytes: size, Mode: mode, Reason: &reason})
			continue
		}
		if err != nil {
			return err
		}
		id, err := blob(fs, storeRoot, body)
		if err != nil {
			return err
		}
		*out = append(*out, ManifestFile{Path: childRel, Blob: &id, Bytes: uint64(len(body)), Mode: mode})
	}
	return nil
}
