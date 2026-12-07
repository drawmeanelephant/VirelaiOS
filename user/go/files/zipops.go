// zipops.go — M224c extraction and creation. Archive bytes are validated by
// virelai/zip; target mutation is contained beneath one pinned destination
// root through ADR 0007 slot-79 operations. Path-based rename, WriteFileSafe,
// FileReplace, and target-derived truncating temporaries are deliberately not
// used here: stages are exclusive creates below the root pin and publication
// is preserve-existing rename between live pins.
package main

import (
	"encoding/binary"
	"sort"
	"strings"
	"unsafe"

	"virelai/vi"
	vzip "virelai/zip"
)

const (
	zipKindAbsent  = 0
	zipKindFile    = 1
	zipKindDir     = 2
	zipKindSymlink = 3
	zipKindOther   = 4

	zipSlotFS      = 79
	zipOpStat      = 0
	zipOpDirOpen   = 4
	zipOpDirPage   = 5
	zipOpDirClose  = 6
	zipOpPinOpen   = 7
	zipOpPinChild  = 8
	zipOpPinClose  = 9
	zipOpCreate    = 11
	zipOpMkdir     = 12
	zipOpRemove    = 13
	zipOpRename    = 14
	zipWireKindOff = 4
)

// zipFsOps is the pinned-backend surface. The production implementation is a
// thin slot-79 veneer; host tests install an in-memory implementation so the
// same planning, lineage, conflict, and publication sequence is exercised.
type zipFsOps interface {
	stat(root, rel string) (int, int64)
	pinOpen(path string) (uint64, int64)
	pinChild(pin uint64, name string) (uint64, int64)
	pinClose(pin uint64)
	pinMkdir(pin uint64, name string) (uint64, int64)
	pinCreate(pin uint64, name string) (int64, int64)
	pinRemove(pin uint64, name string, dir bool) int64
	pinRename(fromPin uint64, from string, toPin uint64, to string) int64
	list(path string) ([]vi.DirItem, int64)
	writeAll(fd int64, body []byte) int64
	syncClose(fd int64) int64
}

type zipSlot79FS struct{}

func zipPtr(s string) uintptr {
	if len(s) == 0 {
		return 0
	}
	return uintptr(unsafe.Pointer(unsafe.StringData(s)))
}

func zipSplitVolume(path string) (string, string, bool) {
	if path == "/host" || path == "/disk" {
		return path, "", true
	}
	if strings.HasPrefix(path, "/host/") {
		return "/host", path[len("/host/"):], true
	}
	if strings.HasPrefix(path, "/disk/") {
		return "/disk", path[len("/disk/"):], true
	}
	return "", "", false
}

func (zipSlot79FS) stat(root, rel string) (int, int64) {
	vroot, vrel, ok := zipSplitVolume(root)
	if !ok {
		return zipKindOther, -vi.ErrEINVAL
	}
	if vrel != "" {
		if rel != "" {
			vrel += "/" + rel
		}
	} else {
		vrel = rel
	}
	var wire [96]byte
	rc := zipRawSvc6(zipSlotFS, zipOpStat, zipPtr(vroot), uintptr(len(vroot)), zipPtr(vrel), uintptr(len(vrel)), uintptr(unsafe.Pointer(&wire[0])))
	if rc < 0 {
		if rc == -vi.ErrENOENT {
			return zipKindAbsent, 0
		}
		return zipKindOther, rc
	}
	switch binary.LittleEndian.Uint32(wire[zipWireKindOff:]) {
	case 0:
		return zipKindFile, 0
	case 1:
		return zipKindDir, 0
	case 2:
		return zipKindSymlink, 0
	default:
		return zipKindOther, 0
	}
}

func (zipSlot79FS) pinOpen(path string) (uint64, int64) {
	root, rel, ok := zipSplitVolume(path)
	if !ok {
		return 0, -vi.ErrEINVAL
	}
	rc := zipRawSvc6(zipSlotFS, zipOpPinOpen, zipPtr(root), uintptr(len(root)), zipPtr(rel), uintptr(len(rel)), 0)
	if rc <= 0 {
		return 0, rc
	}
	return uint64(rc), 0
}

func (zipSlot79FS) pinChild(pin uint64, name string) (uint64, int64) {
	rc := zipRawSvc6(zipSlotFS, zipOpPinChild, uintptr(pin), zipPtr(name), uintptr(len(name)), 0, 0)
	if rc <= 0 {
		return 0, rc
	}
	return uint64(rc), 0
}
func (zipSlot79FS) pinClose(pin uint64) {
	_ = zipRawSvc6(zipSlotFS, zipOpPinClose, uintptr(pin), 0, 0, 0, 0)
}
func (zipSlot79FS) pinMkdir(pin uint64, name string) (uint64, int64) {
	rc := zipRawSvc6(zipSlotFS, zipOpMkdir, uintptr(pin), zipPtr(name), uintptr(len(name)), 0, 0)
	if rc <= 0 {
		return 0, rc
	}
	return uint64(rc), 0
}
func (zipSlot79FS) pinCreate(pin uint64, name string) (int64, int64) {
	rc := zipRawSvc6(zipSlotFS, zipOpCreate, uintptr(pin), zipPtr(name), uintptr(len(name)), 0, 0)
	if rc < 0 {
		return -1, rc
	}
	return rc, 0
}
func (zipSlot79FS) pinRemove(pin uint64, name string, dir bool) int64 {
	kind := uintptr(0)
	if dir {
		kind = 1
	}
	return zipRawSvc6(zipSlotFS, zipOpRemove, uintptr(pin), zipPtr(name), uintptr(len(name)), kind, 0)
}
func (zipSlot79FS) pinRename(fromPin uint64, from string, toPin uint64, to string) int64 {
	packed := uintptr(len(from)&0xffff) | uintptr(len(to)&0xffff)<<16
	return zipRawSvc6(zipSlotFS, zipOpRename, uintptr(fromPin), zipPtr(from), uintptr(toPin), zipPtr(to), packed)
}

// list drains one slot-79 directory snapshot for either contained volume.
// The page wire is a 16-byte header followed by sixteen 360-byte rows:
// 256 name bytes, u16 length, six reserved bytes, then the 96-byte metadata
// wire whose kind and size offsets are 4 and 24.
func (zipSlot79FS) list(path string) ([]vi.DirItem, int64) {
	root, rel, ok := zipSplitVolume(path)
	if !ok {
		return nil, -vi.ErrEINVAL
	}
	tok := zipRawSvc6(zipSlotFS, zipOpDirOpen, zipPtr(root), uintptr(len(root)), zipPtr(rel), uintptr(len(rel)), 0)
	if tok <= 0 {
		return nil, tok
	}
	const (
		pageRows  = 16
		rowBytes  = 360
		pageBytes = 16 + pageRows*rowBytes
	)
	var page [pageBytes]byte
	var out []vi.DirItem
	offset := uint64(0)
	for {
		n := zipRawSvc6(zipSlotFS, zipOpDirPage, uintptr(tok), uintptr(offset), pageRows, uintptr(unsafe.Pointer(&page[0])), 0)
		if n < 0 {
			_ = zipRawSvc6(zipSlotFS, zipOpDirClose, uintptr(tok), 0, 0, 0, 0)
			return nil, n
		}
		if n == 0 {
			break
		}
		for i := int64(0); i < n; i++ {
			base := 16 + int(i)*rowBytes
			nlen := int(binary.LittleEndian.Uint16(page[base+256:]))
			if nlen <= 0 || nlen > 255 {
				_ = zipRawSvc6(zipSlotFS, zipOpDirClose, uintptr(tok), 0, 0, 0, 0)
				return nil, -vi.ErrEINVAL
			}
			kind := binary.LittleEndian.Uint32(page[base+264+4:])
			size := binary.LittleEndian.Uint64(page[base+264+24:])
			out = append(out, vi.DirItem{
				Name:  string(page[base : base+nlen]),
				IsDir: kind == 1,
				Size:  size,
				Kind:  kind,
			})
		}
		offset += uint64(n)
		if binary.LittleEndian.Uint32(page[12:]) != 0 {
			break
		}
	}
	if rc := zipRawSvc6(zipSlotFS, zipOpDirClose, uintptr(tok), 0, 0, 0, 0); rc < 0 {
		return nil, rc
	}
	return out, 0
}

func (zipSlot79FS) writeAll(fd int64, body []byte) int64 {
	n, rc := vi.FileWriteAll(uint32(fd), body)
	if rc < 0 {
		return rc
	}
	if n != len(body) {
		return -vi.ErrENOSPC
	}
	return 0
}
func (zipSlot79FS) syncClose(fd int64) int64 {
	rc := vi.FileSync(uint32(fd))
	vi.FileClose(uint32(fd))
	return rc
}

var zipFS zipFsOps = zipSlot79FS{}

// --- destination tree planning ---------------------------------------------

type zipPlanEnt struct {
	name string // archive-relative, '/' separators, no trailing slash
	dir  bool
	leaf bool // explicit empty directory
	idx  int
	kids int
}

func zipFoldRel(rel string) string {
	// Destination-tree equivalence is deliberately conservative: ASCII case
	// folding is exact, and any component containing non-ASCII bytes shares
	// one collision class because the mounted backend may apply Unicode
	// normalization or wider folding that GOFILES cannot enumerate.
	parts := strings.Split(strings.TrimSuffix(rel, "/"), "/")
	for i, p := range parts {
		ascii := true
		for j := 0; j < len(p); j++ {
			if p[j] >= 0x80 {
				ascii = false
				break
			}
		}
		if ascii {
			parts[i] = strings.ToLower(p)
		} else {
			parts[i] = "\x00unicode\x00"
		}
	}
	return strings.Join(parts, "/")
}

func zipVolumeDepth(path string) (int, bool) {
	_, rel, ok := zipSplitVolume(path)
	if !ok {
		return 0, false
	}
	if rel == "" {
		return 0, true
	}
	return len(strings.Split(rel, "/")), true
}

func zipDepthLimit(rootPath string) int {
	if rootPath == "/disk" || strings.HasPrefix(rootPath, "/disk/") {
		return 8 // VLFS's whole-path depth bound
	}
	return 16 // one slot-79 root join plus descendant mutation chain
}

// planZipExtract expands implicit parents and applies the complete tree
// collision rules under the documented conservative equivalence key. ASCII is
// case-folded; non-ASCII names are opaque here, and the backend's no-follow
// object types remain authoritative during preflight.
func planZipExtract(a *vzip.Archive) ([]zipPlanEnt, string) {
	type node struct {
		dir  bool
		leaf bool
		idx  int
		kids int
	}
	nodes := map[string]*node{}
	order := []string{}
	get := func(rel string) *node {
		key := zipFoldRel(rel)
		n := nodes[key]
		if n == nil {
			n = &node{idx: -1}
			nodes[key] = n
			order = append(order, rel)
		}
		return n
	}
	for i, e := range a.Entries {
		rel := strings.TrimSuffix(e.Name, "/")
		parts := strings.Split(rel, "/")
		for k := 1; k < len(parts); k++ {
			n := get(strings.Join(parts[:k], "/"))
			if !n.dir && n.idx >= 0 {
				return nil, vzip.RefuseMalformed
			}
			n.dir = true
			n.kids++
		}
		n := get(rel)
		if e.Dir {
			if n.idx >= 0 && !n.dir {
				return nil, vzip.RefuseMalformed
			}
			n.dir, n.leaf, n.idx = true, true, i
		} else {
			if n.dir || n.idx >= 0 {
				return nil, vzip.RefuseMalformed
			}
			n.idx = i
		}
	}
	for key, n := range nodes {
		if n.dir && n.kids > 0 {
			n.leaf = false
		}
		parts := strings.Split(key, "/")
		for k := 1; k < len(parts); k++ {
			p := nodes[strings.Join(parts[:k], "/")]
			if p != nil && !p.dir {
				return nil, vzip.RefuseMalformed
			}
		}
	}
	out := make([]zipPlanEnt, 0, len(order))
	for _, rel := range order {
		n := nodes[zipFoldRel(rel)]
		out = append(out, zipPlanEnt{name: rel, dir: n.dir, leaf: n.leaf, idx: n.idx, kids: n.kids})
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].dir != out[j].dir {
			return out[i].dir
		}
		return out[i].name < out[j].name
	})
	return out, ""
}

func zipPinErr(rc int64) string {
	switch rc {
	case -vi.ErrENOENT:
		return vzip.RefuseTargetInvalid
	case vi.ErrFileExists:
		return vzip.RefuseTargetExists
	case -vi.ErrENOSYS, -vi.ErrEINVAL, -vi.ErrEACCES:
		return vzip.RefuseTargetInvalid
	default:
		if rc == -4 { // metadata ContainmentUnavailable / unavailable backend
			return vzip.RefuseTargetInvalid
		}
		return vzip.RefuseTargetIO
	}
}

// descend reaches the directory named by parts below root. When create is
// true missing components are exclusively mkdir'ed and then pinned. Parent
// pins are closed after their child pin exists; the child was still reached
// by an unbroken pinned chain, and closing parents keeps the kernel's small
// handle budget available at depth eight.
func zipDescend(fs zipFsOps, root uint64, parts []string, create bool) (uint64, string) {
	cur := root
	for _, part := range parts {
		child, rc := fs.pinChild(cur, part)
		if rc == -vi.ErrENOENT && create {
			// Op 12 creates the directory and returns it pinned. Ownership of
			// that pin passes directly to this descent; asking op 8 for a
			// second pin would leak the first until the kernel handle budget
			// refused a valid archive.
			child, rc = fs.pinMkdir(cur, part)
		}
		if rc < 0 || child == 0 {
			if cur != root {
				fs.pinClose(cur)
			}
			if rc == -vi.ErrENOENT {
				return 0, vzip.RefuseTargetIO
			}
			return 0, zipPinErr(rc)
		}
		if cur != root {
			fs.pinClose(cur)
		}
		cur = child
	}
	return cur, ""
}

func zipParentParts(rel string) []string {
	i := strings.LastIndexByte(rel, '/')
	if i < 0 {
		return nil
	}
	return strings.Split(rel[:i], "/")
}

func zipBaseLeaf(rel string) string {
	i := strings.LastIndexByte(rel, '/')
	return rel[i+1:]
}

// preflightDestination inspects one logical node and, when the exact name is
// absent, its existing parent for a backend-equivalent alias. The fold is the
// documented conservative superset from zipFoldRel: exact stat answers remain
// authoritative, and an alias carries the existing row's type into the same
// reuse/conflict rules.
func preflightDestination(fs zipFsOps, rootPath, rel string) (int, string) {
	kind, src := fs.stat(rootPath, rel)
	if src < 0 {
		return zipKindOther, zipPinErr(src)
	}
	if kind != zipKindAbsent {
		return kind, ""
	}
	parentRel := ""
	if i := strings.LastIndexByte(rel, '/'); i >= 0 {
		parentRel = rel[:i]
	}
	pk, src := fs.stat(rootPath, parentRel)
	if src < 0 {
		return zipKindOther, zipPinErr(src)
	}
	if pk != zipKindDir {
		return zipKindAbsent, ""
	}
	parentPath := rootPath
	if parentRel != "" {
		var ok bool
		parentPath, ok = zipTargetJoin(rootPath, parentRel)
		if !ok {
			return zipKindOther, vzip.RefuseTargetInvalid
		}
	}
	items, rc := fs.list(parentPath)
	if rc < 0 {
		return zipKindOther, zipPinErr(rc)
	}
	leafFold := zipFoldRel(zipBaseLeaf(rel))
	for _, it := range items {
		if zipFoldRel(it.Name) != leafFold {
			continue
		}
		if it.IsDir {
			return zipKindDir, ""
		}
		if it.Kind == 2 || it.Kind == uint32(zipKindSymlink) {
			return zipKindOther, ""
		}
		return zipKindFile, ""
	}
	return zipKindAbsent, ""
}

// extractZipArchive implements D6's ordering: pin the existing destination,
// validate every archive byte and target before the first write, then create
// directories and publish files beneath admissible pins only.
func extractZipArchive(a *vzip.Archive, rootPath string) (int, string) {
	fs := zipFS
	root, rc := fs.pinOpen(rootPath)
	if rc < 0 || root == 0 {
		return 0, zipPinErr(rc)
	}
	files := 0
	fail := ""
	defer func() {
		if root != 0 {
			fs.pinClose(root)
		}
	}()

	if r := a.ValidatePayloads(); r != "" {
		return 0, r
	}
	plan, refuse := planZipExtract(a)
	if refuse != "" {
		return 0, refuse
	}
	rootDepth, rootOK := zipVolumeDepth(rootPath)
	if !rootOK {
		return 0, vzip.RefuseTargetInvalid
	}
	depthLimit := zipDepthLimit(rootPath)
	// Preflight every logical destination before any mutation. stat is a
	// no-follow metadata walk; mutation below uses only pins.
	for _, p := range plan {
		depth := len(strings.Split(p.name, "/"))
		if rootDepth+depth > depthLimit || len(rootPath)+1+len(p.name) > 512 {
			return 0, vzip.RefuseTargetInvalid
		}
		kind, why := preflightDestination(fs, rootPath, p.name)
		if why != "" {
			return 0, why
		}
		switch kind {
		case zipKindSymlink, zipKindOther:
			return 0, vzip.RefuseTargetInvalid
		case zipKindFile:
			return 0, vzip.RefuseTargetExists
		case zipKindDir:
			if !p.dir || p.leaf {
				return 0, vzip.RefuseTargetExists
			}
		}
	}

	// Directories first, preserving explicit empty directories. Existing
	// reusable directories are harmless: pinChild simply descends into them.
	for _, p := range plan {
		if !p.dir {
			continue
		}
		pin, why := zipDescend(fs, root, strings.Split(p.name, "/"), true)
		if why != "" {
			return files, why
		}
		if pin != root {
			fs.pinClose(pin)
		}
	}

	stageSeq := uint32(0)
	for _, p := range plan {
		if p.dir {
			continue
		}
		body, refuse := a.Data(p.idx)
		if refuse != "" {
			return files, refuse
		}
		var stage string
		var fd int64
		created := false
		for try := 0; try < 4 && !created; try++ {
			stageSeq++
			nonce := carryRandom32()
			stage = ".zipst-" + carryHex8(uint32(stageSeq)^nonce)
			var crc int64
			fd, crc = fs.pinCreate(root, stage)
			if crc >= 0 {
				created = true
			} else if crc != vi.ErrFileExists {
				return files, zipPinErr(crc)
			}
		}
		if !created {
			return files, vzip.RefuseTargetExists
		}
		if rc := fs.writeAll(fd, body); rc < 0 {
			vi.FileClose(uint32(fd))
			_ = fs.pinRemove(root, stage, false) // exact stage whose create succeeded
			return files, vzip.RefuseTargetIO
		}
		if rc := fs.syncClose(fd); rc < 0 {
			_ = fs.pinRemove(root, stage, false)
			return files, vzip.RefuseTargetIO
		}
		pin, why := zipDescend(fs, root, zipParentParts(p.name), false)
		if why != "" {
			// The rename was never submitted, so the stage is unambiguous and
			// may be cleaned up.
			_ = fs.pinRemove(root, stage, false)
			return files, why
		}
		rc = fs.pinRename(root, stage, pin, zipBaseLeaf(p.name))
		if pin != root {
			fs.pinClose(pin)
		}
		if rc < 0 {
			// A negative answer can include an unknown transport outcome; D6
			// forbids deleting ambiguous objects, so the exact stage is left.
			return files, zipPinErr(rc)
		}
		files++
	}
	return files, fail
}

// --- model verbs -------------------------------------------------------------

func zipBaseName(name string) string {
	base := name
	if i := strings.LastIndexByte(base, '.'); i > 0 {
		base = base[:i]
	}
	if !validName(base) || base == "" {
		return "EXTRACT"
	}
	return base
}

// startZipExtract asks for the destination explicitly. The editable default
// is the archive's real parent inside the browser, or the current directory
// when the gesture started on the archive row; Enter commits the displayed
// path and D6's complete conflict preflight still runs before mutation.
func (m *model) startZipExtract(dest string) {
	if m.tar == nil || m.tar.z == nil {
		m.status = "zip extract: not in a zip"
		return
	}
	m.mode = modeZipDest
	m.input = dest
	m.status = "zip extract destination"
}

func (m *model) commitZipExtract() {
	dest := m.input
	m.mode = modeNormal
	m.input = ""
	if dest == "" {
		m.status = "zip extract cancelled"
		return
	}
	m.extractZipInto(dest)
}

// extractZipInto runs extraction into the existing real directory the
// destination prompt displayed.
func (m *model) extractZipInto(dest string) {
	if m.tar == nil || m.tar.z == nil {
		m.status = "zip extract: not in a zip"
		return
	}
	n, refuse := extractZipArchive(m.tar.z, dest)
	if refuse != "" {
		m.emit(markerZipExtract + m.tar.name + " refused " + refuse)
		m.status = "zip extract stopped: " + refuse
		return
	}
	m.emit(markerZipExtract + m.tar.name + " files=" + vi.Itoa64(int64(n)) + " dir=" + baseName(dest))
	m.status = "zip extracted " + vi.Itoa64(int64(n)) + " files"
	m.notifyToast("extracted " + vi.Itoa64(int64(n)) + " files")
}

// zipReadWhole reads up to max bytes without vi.ReadFileAll's 256 KiB
// document ceiling. ZIP input entries may be as large as 2 MiB; clamping
// them there would silently archive a valid-CRC prefix.
func zipReadWhole(path string, max int) ([]byte, int64) {
	h, rc := vi.FileOpen(path, vi.ModeRead)
	if rc < 0 {
		return nil, rc
	}
	defer vi.FileClose(uint32(h))
	capHint := max
	if capHint > 64*1024 {
		capHint = 64 * 1024
	}
	out := make([]byte, 0, capHint)
	buf := make([]byte, 32*1024)
	for len(out) < max {
		take := len(buf)
		if rem := max - len(out); rem < take {
			take = rem
		}
		n, rc := vi.FileRead(uint32(h), buf[:take])
		if rc < 0 {
			return nil, rc
		}
		if n == 0 {
			break
		}
		out = append(out, buf[:n]...)
	}
	return out, 0
}

var zipReadFile = zipReadWhole

// zipAppendTree walks one marked root using the complete paged listing seam.
// Only empty directory rows are explicit, so they round-trip; Build sorts the
// final names bytewise and revalidates every bound before publication.
func zipAppendTree(parent, rel string, isDir bool, rows *[]vzip.Input, depth int) string {
	return zipAppendTreeKind(parent, rel, isDir, rows, depth, zipKindAbsent)
}

func zipAppendTreeKind(parent, rel string, isDir bool, rows *[]vzip.Input, depth int, hinted int) string {
	if depth > vzip.MaxDepth {
		return vzip.RefuseNameTooDeep
	}
	p, ok := zipTargetJoin(parent, rel)
	if !ok {
		return vzip.RefuseTargetInvalid
	}
	kind := hinted
	if kind == zipKindAbsent {
		var src int64
		kind, src = zipFS.stat(parent, rel)
		if src < 0 {
			if src == -vi.ErrEACCES {
				return vzip.RefuseUnsupportedEntry
			}
			return vzip.RefuseTargetIO
		}
	}
	switch kind {
	case zipKindSymlink:
		return vzip.RefuseSymlink
	case zipKindOther:
		return vzip.RefuseDevice
	case zipKindAbsent:
		return vzip.RefuseTargetIO
	}
	if (kind == zipKindDir) != isDir {
		return vzip.RefuseTargetIO
	}
	if kind == zipKindFile {
		body, rc := zipReadFile(p, vzip.MaxEntryBytes+1)
		if rc < 0 {
			return vzip.RefuseTargetIO
		}
		if len(body) > vzip.MaxEntryBytes {
			return vzip.RefuseEntryTooLarge
		}
		*rows = append(*rows, vzip.Input{Name: rel, Data: body})
		return ""
	}
	list, rc := zipFS.list(p)
	if rc < 0 {
		if rc == -vi.ErrEACCES {
			return vzip.RefuseUnsupportedEntry
		}
		return vzip.RefuseTargetIO
	}
	sortedItems(list)
	// D7 narrows directory entries to empty directories. A non-empty parent
	// is represented implicitly by its descendants, so round-tripped output
	// does not encode redundant directory rows.
	if len(list) == 0 {
		*rows = append(*rows, vzip.Input{Name: rel + "/", Dir: true})
	}
	for _, it := range list {
		child := rel + "/" + it.Name
		if len(child) > vzip.MaxNameBytes {
			return vzip.RefuseNameTooLong
		}
		childKind := zipKindOther
		switch it.Kind {
		case 0:
			childKind = zipKindFile
		case 1:
			childKind = zipKindDir
		case 2:
			childKind = zipKindSymlink
		}
		if refuse := zipAppendTreeKind(parent, child, it.IsDir, rows, depth+1, childKind); refuse != "" {
			return refuse
		}
	}
	return ""
}

// zipTargetJoin joins an already validated slash-separated archive relative
// path beneath base one component at a time, keeping GOFILES' own path cap.
func zipTargetJoin(base, rel string) (string, bool) {
	out := base
	for _, part := range strings.Split(rel, "/") {
		var ok bool
		out, ok = joinPath(out, part)
		if !ok {
			return "", false
		}
	}
	return out, true
}

// publishZipOutput stages and publishes one output file below the pinned
// current directory. Existing output is a conflict unless a future save-picker
// confirmation explicitly authorizes replacement; this unconfirmed path never
// overwrites.
func publishZipOutput(dir, name string, blob []byte) string {
	fs := zipFS
	root, rc := fs.pinOpen(dir)
	if rc < 0 || root == 0 {
		return zipPinErr(rc)
	}
	defer fs.pinClose(root)
	kind, src := fs.stat(dir, name)
	if src < 0 {
		return zipPinErr(src)
	}
	if kind != zipKindAbsent {
		return vzip.RefuseTargetExists
	}
	stage := ".zipout-" + carryHex8(carryRandom32())
	fd, crc := fs.pinCreate(root, stage)
	if crc < 0 {
		return zipPinErr(crc)
	}
	if rc := fs.writeAll(fd, blob); rc < 0 {
		vi.FileClose(uint32(fd))
		_ = fs.pinRemove(root, stage, false)
		return vzip.RefuseTargetIO
	}
	if rc := fs.syncClose(fd); rc < 0 {
		_ = fs.pinRemove(root, stage, false)
		return vzip.RefuseTargetIO
	}
	if rc := fs.pinRename(root, stage, root, name); rc < 0 {
		if rc == vi.ErrFileExists {
			// Preserve-existing rename answers EEXIST before mutation, so this
			// stage is unambiguously still the exact object this operation made.
			_ = fs.pinRemove(root, stage, false)
		}
		return zipPinErr(rc)
	}
	return ""
}

// createZipFromMarks serializes the marked real files/directories in listing
// order. The output is MARKS.ZIP in the current directory and is published
// only when that name is absent.
func (m *model) createZipFromMarks() {
	if m.tar != nil {
		m.tarReadOnly("zip-create")
		return
	}
	if m.atPseudo() {
		return
	}
	names := m.markedSetAll()
	if len(names) == 0 {
		m.status = "zip create: no marks"
		return
	}
	// Establish backend admissibility before reading any input. On the legacy
	// channel this fails closed here, so a symlink or special file is never
	// opened merely to have publication refuse later.
	probe, prc := zipFS.pinOpen(m.path)
	if prc < 0 || probe == 0 {
		refuse := zipPinErr(prc)
		m.emit(markerZipCreate + "refused " + refuse)
		m.status = "zip create: " + refuse
		return
	}
	zipFS.pinClose(probe)
	rows := make([]vzip.Input, 0, len(names))
	for _, name := range names {
		isDir := false
		for i := 0; i < m.n; i++ {
			if m.entries[i].NameString() == name {
				isDir = m.entries[i].Dir()
				break
			}
		}
		if refuse := zipAppendTree(m.path, name, isDir, &rows, 1); refuse != "" {
			m.emit(markerZipCreate + "refused " + refuse)
			m.status = "zip create: " + refuse
			return
		}
	}
	blob, refuse := vzip.Build(rows)
	if refuse != "" {
		m.emit(markerZipCreate + "refused " + refuse)
		m.status = "zip create: " + refuse
		return
	}
	if refuse := publishZipOutput(m.path, "MARKS.ZIP", blob); refuse != "" {
		m.emit(markerZipCreate + "refused " + refuse)
		m.status = "zip create: " + refuse
		return
	}
	m.emit(markerZipCreate + "MARKS.ZIP entries=" + vi.Itoa64(int64(len(rows))) +
		" bytes=" + vi.Itoa64(int64(len(blob))))
	m.status = "created MARKS.ZIP"
	m.notifyToast("created MARKS.ZIP")
	m.refresh()
	m.status = "created MARKS.ZIP"
}

// zipVerb dispatches z: inside a ZIP it extracts into the archive's real
// parent; on a selected ZIP row it extracts into the current real directory;
// otherwise it creates an archive from the marked set.
func (m *model) zipVerb() {
	if m.tar != nil && m.tar.z != nil {
		m.startZipExtract(m.tar.dir)
		return
	}
	if m.tar == nil && !m.atPseudo() {
		if e, ok := m.selEntry(); ok && !e.Dir() && isZipName(e.NameString()) && len(m.markedSetAll()) == 0 {
			dest := m.path
			m.enterTar(e)
			if m.tar != nil && m.tar.z != nil {
				m.startZipExtract(dest)
			}
			return
		}
	}
	m.createZipFromMarks()
}
