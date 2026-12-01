package main

import (
	"os"
	"sort"
	"strconv"
	"strings"
)

// The incremental cache is content-addressed by BUILD INPUTS, not by output
// bytes: the key canonicalizes the package's selected sources, the resolved
// dependency archive identities, the toolchain image identity, and the
// importcfg/pkgdb disposition. A cache object is committed by publishing the
// payload first and its metadata second; readers validate the pair AND the
// payload hash before use, so a crash between the two publishes is residue,
// never a hit. Payload bytes themselves are written through the platform's
// temp+fsync+rename publish primitive.
//
// Bounds and removal contract: at most cacheMaxEntries entries and
// cacheMaxBytes payload bytes are retained. Publication evicts the
// least-recently-used entry (ties by key, for determinism) until both bounds
// hold. Corrupt entries are removed immediately and rebuilt; `gobuild cache
// clean` removes the whole cache tree without touching sources or products.
const (
	cacheFormat     = "gobuild-cache-v1"
	cacheIndexFmt   = "gobuild-cache-index-v1"
	cacheMaxEntries = 128
	cacheMaxBytes   = 32 * 1024 * 1024
)

// CacheStats is the build-visible hit/miss/rebuild ledger. Hits and misses
// count lookups (compile artifacts plus the final link artifact); rebuilds
// count toolchain children actually spawned. Corrupt lookups also count as
// misses because no usable artifact existed.
type CacheStats struct {
	Hits     int
	Misses   int
	Rebuilds int
	Corrupt  int
	Evicted  int
	Stores   int
}

// CacheEvent is one user-visible cache decision in build order.
type CacheEvent struct {
	Event   string // hit, miss, rebuild, corrupt, evict, error
	Package string
	Key     string
	Detail  string
}

func (e CacheEvent) line() string {
	s := "cache " + e.Event + " " + e.Package
	if e.Key != "" {
		n := len(e.Key)
		if n > 12 {
			n = 12
		}
		s += " key=" + e.Key[:n]
	}
	if e.Detail != "" {
		s += " " + e.Detail
	}
	return s
}

type cacheEntry struct {
	key     string
	kind    string // compile | link
	pkg     string
	sha     string // sha256 of the payload bytes
	bytes   int
	lastuse uint64
	obj     string
	meta    string
}

type pkgCache struct {
	root       string
	entries    map[string]*cacheEntry
	seq        uint64
	totalBytes int
	stats      CacheStats
	events     []CacheEvent
}

func cacheRoot(workdir string) string   { return joinPath(workdir, "C") }
func cacheIndexPath(root string) string { return joinPath(root, "INDEX.TXT") }

func openCache(workdir string) *pkgCache {
	c := &pkgCache{root: cacheRoot(workdir), entries: map[string]*cacheEntry{}, seq: 1}
	if err := mkdirAll(c.root); err != nil {
		c.events = append(c.events, CacheEvent{Event: "error", Package: "cache", Detail: "mkdir"})
		return c
	}
	c.scan()
	c.loadIndex()
	// The bounds are a property of the cache, not only of the last store:
	// enforce them on open too so residue from an interrupted or older run
	// cannot survive indefinitely above the contract.
	c.evict()
	return c
}

// scan reconstructs the entry table from metadata files. Object-without-meta
// is unpublished residue and is removed quietly; meta-without-object or a
// malformed commit record is corruption and is removed under the named
// cache_corrupt behavior. Payload hash validation happens at lookup time so
// opening the cache does not read every artifact in a large cache.
func (c *pkgCache) scan() {
	top, err := dirEntries(c.root)
	if err != nil {
		return
	}
	for _, d1 := range top {
		path1 := joinPath(c.root, d1.name)
		if !d1.isDir {
			if d1.name != "INDEX.TXT" {
				_ = os.Remove(path1)
			}
			continue
		}
		if !validCacheNamePart(d1.name, 13) {
			_ = removeTree(path1)
			continue
		}
		dir1 := path1
		second, err := dirEntries(dir1)
		if err != nil {
			continue
		}
		for _, d2 := range second {
			path2 := joinPath(dir1, d2.name)
			if !d2.isDir {
				_ = os.Remove(path2)
				continue
			}
			if !validCacheNamePart(d2.name, 13) {
				_ = removeTree(path2)
				continue
			}
			dir2 := path2
			files, err := dirEntries(dir2)
			if err != nil {
				continue
			}
			type pair struct{ obj, meta string }
			pairs := map[string]*pair{}
			for _, f := range files {
				path := joinPath(dir2, f.name)
				if f.isDir {
					_ = removeTree(path)
					continue
				}
				if strings.HasSuffix(f.name, ".A") && validCacheNamePart(strings.TrimSuffix(f.name, ".A"), 26) {
					stem := strings.TrimSuffix(f.name, ".A")
					if pairs[stem] == nil {
						pairs[stem] = &pair{}
					}
					pairs[stem].obj = path
				} else if strings.HasSuffix(f.name, ".M") && validCacheNamePart(strings.TrimSuffix(f.name, ".M"), 26) {
					stem := strings.TrimSuffix(f.name, ".M")
					if pairs[stem] == nil {
						pairs[stem] = &pair{}
					}
					pairs[stem].meta = path
				} else {
					// A fixed-name publish temp (for example .A~) or any other
					// foreign file in the cache-owned leaf is residue, never an
					// entry. Sweep it here so crash residue cannot escape the
					// cache's byte bound.
					_ = os.Remove(path)
				}
			}
			var stems []string
			for stem := range pairs {
				stems = append(stems, stem)
			}
			sort.Strings(stems)
			for _, stem := range stems {
				p := pairs[stem]
				switch {
				case p.obj != "" && p.meta == "":
					_ = os.Remove(p.obj) // crash residue before the commit record
				case p.obj == "" && p.meta != "":
					c.noteCorrupt("cache", "", "missing_object")
					_ = os.Remove(p.meta)
				default:
					b, err := readFile(p.meta)
					if err != nil {
						c.noteCorrupt("cache", "", "missing_metadata")
						c.removePair(p.obj, p.meta)
						continue
					}
					e, ok := parseCacheMeta(string(b))
					if !ok {
						c.noteCorrupt("cache", "", "bad_metadata")
						c.removePair(p.obj, p.meta)
						continue
					}
					e.obj, e.meta = p.obj, p.meta
					wantObj, wantMeta := cacheObjectPaths(c.root, e.key)
					if wantObj != e.obj || wantMeta != e.meta {
						c.noteCorrupt(e.pkg, e.key, "misplaced_entry")
						c.removePair(p.obj, p.meta)
						continue
					}
					c.entries[e.key] = e
					c.totalBytes += e.bytes
				}
			}
		}
	}
}

func (c *pkgCache) loadIndex() {
	b, err := readFile(cacheIndexPath(c.root))
	if err != nil {
		return
	}
	lines := strings.Split(strings.TrimSuffix(string(b), "\n"), "\n")
	if len(lines) == 0 || lines[0] != cacheIndexFmt {
		return
	}
	var maxuse uint64
	for _, line := range lines[1:] {
		fields := strings.Fields(line)
		if len(fields) != 2 || !validHex(fields[0], 64) {
			continue
		}
		use, err := strconv.ParseUint(fields[1], 10, 64)
		if err != nil {
			continue
		}
		if e := c.entries[fields[0]]; e != nil {
			e.lastuse = use
		}
		if use > maxuse {
			maxuse = use
		}
	}
	c.seq = maxuse + 1
}

func (c *pkgCache) writeIndex() {
	var keys []string
	for k := range c.entries {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	var b strings.Builder
	b.WriteString(cacheIndexFmt + "\n")
	for _, k := range keys {
		b.WriteString(k + " " + strconv.FormatUint(c.entries[k].lastuse, 10) + "\n")
	}
	_ = atomicWriteFile(cacheIndexPath(c.root), []byte(b.String()))
}

func (c *pkgCache) touch(e *cacheEntry) {
	c.seq++
	e.lastuse = c.seq
	c.writeIndex()
}

func (c *pkgCache) noteCorrupt(pkg, key, detail string) {
	c.stats.Corrupt++
	c.events = append(c.events, CacheEvent{Event: "corrupt", Package: pkg, Key: key, Detail: detail})
}

func (c *pkgCache) removePair(obj, meta string) {
	if obj != "" {
		_ = os.Remove(obj)
	}
	if meta != "" {
		_ = os.Remove(meta)
	}
}

func (c *pkgCache) removeEntry(e *cacheEntry) {
	c.removePair(e.obj, e.meta)
	if old := c.entries[e.key]; old != nil {
		c.totalBytes -= old.bytes
		delete(c.entries, e.key)
	}
}

// lookup validates the committed metadata, the payload length/hash, and the
// artifact magic before returning payload bytes. Corruption is never a build
// failure by itself: the entry is removed and the caller rebuilds under the
// named cache_corrupt behavior.
func (c *pkgCache) lookup(key, kind, pkg string) ([]byte, bool) {
	e := c.entries[key]
	if e == nil {
		c.stats.Misses++
		c.events = append(c.events, CacheEvent{Event: "miss", Package: pkg, Key: key})
		return nil, false
	}
	bad := ""
	switch {
	case e.kind != kind || e.pkg != pkg:
		bad = "wrong_entry"
	default:
		b, err := readFile(e.obj)
		if err != nil {
			bad = "missing_object"
		} else if len(b) != e.bytes || sha256HexOf(b) != e.sha {
			bad = "hash_mismatch"
		} else if kind == "compile" && !validArchiveBytes(b) {
			bad = "bad_archive"
		} else if kind == "link" && !validELFBytes(b) {
			bad = "bad_elf"
		} else {
			c.stats.Hits++
			c.events = append(c.events, CacheEvent{Event: "hit", Package: pkg, Key: key})
			c.touch(e)
			return b, true
		}
	}
	c.stats.Misses++
	c.noteCorrupt(pkg, key, bad)
	c.removeEntry(e)
	c.writeIndex()
	return nil, false
}

func (c *pkgCache) noteRebuild(pkg, key string) {
	c.stats.Rebuilds++
	c.events = append(c.events, CacheEvent{Event: "rebuild", Package: pkg, Key: key})
}

// store publishes payload then metadata. The metadata file is the commit
// record: a scan that finds payload without it removes residue rather than
// trusting it, and lookup still validates metadata and payload bytes together.
func (c *pkgCache) store(key, kind, pkg string, payload []byte) {
	obj, meta := cacheObjectPaths(c.root, key)
	if obj == "" {
		return
	}
	if err := mkdirAll(parentPath(obj)); err != nil {
		c.events = append(c.events, CacheEvent{Event: "error", Package: pkg, Key: key, Detail: "store_mkdir"})
		return
	}
	if err := atomicWriteFile(obj, payload); err != nil {
		c.events = append(c.events, CacheEvent{Event: "error", Package: pkg, Key: key, Detail: "store_object"})
		return
	}
	e := &cacheEntry{key: key, kind: kind, pkg: pkg,
		sha: sha256HexOf(payload), bytes: len(payload), obj: obj, meta: meta}
	if err := atomicWriteFile(meta, []byte(renderCacheMeta(e))); err != nil {
		_ = os.Remove(obj)
		c.events = append(c.events, CacheEvent{Event: "error", Package: pkg, Key: key, Detail: "store_metadata"})
		return
	}
	if old := c.entries[key]; old != nil {
		c.totalBytes -= old.bytes
	}
	c.entries[key] = e
	c.totalBytes += e.bytes
	c.stats.Stores++
	c.touch(e)
	c.evict()
	c.writeIndex()
}

// evict enforces the two hard bounds by deterministic LRU. The index update
// is part of the same publication path, so recency survives rebuilds.
func (c *pkgCache) evict() {
	for len(c.entries) > cacheMaxEntries || c.totalBytes > cacheMaxBytes {
		var victim *cacheEntry
		for _, e := range c.entries {
			if victim == nil || e.lastuse < victim.lastuse ||
				(e.lastuse == victim.lastuse && e.key < victim.key) {
				victim = e
			}
		}
		if victim == nil {
			return
		}
		c.removeEntry(victim)
		c.stats.Evicted++
		c.events = append(c.events, CacheEvent{Event: "evict", Package: victim.pkg,
			Key: victim.key, Detail: "lru"})
	}
}

func renderCacheMeta(e *cacheEntry) string {
	return cacheFormat + "\n" +
		"key " + e.key + "\n" +
		"kind " + e.kind + "\n" +
		"package " + strconv.Quote(e.pkg) + "\n" +
		"sha256 " + e.sha + "\n" +
		"bytes " + strconv.Itoa(e.bytes) + "\n"
}

func parseCacheMeta(text string) (*cacheEntry, bool) {
	lines := strings.Split(strings.TrimSuffix(text, "\n"), "\n")
	if len(lines) != 6 || lines[0] != cacheFormat {
		return nil, false
	}
	e := &cacheEntry{}
	if !strings.HasPrefix(lines[1], "key ") {
		return nil, false
	}
	e.key = strings.TrimPrefix(lines[1], "key ")
	if !validHex(e.key, 64) {
		return nil, false
	}
	if !strings.HasPrefix(lines[2], "kind ") {
		return nil, false
	}
	e.kind = strings.TrimPrefix(lines[2], "kind ")
	if e.kind != "compile" && e.kind != "link" {
		return nil, false
	}
	if !strings.HasPrefix(lines[3], "package ") {
		return nil, false
	}
	pkg, err := strconv.Unquote(strings.TrimPrefix(lines[3], "package "))
	if err != nil {
		return nil, false
	}
	e.pkg = pkg
	if !strings.HasPrefix(lines[4], "sha256 ") {
		return nil, false
	}
	e.sha = strings.TrimPrefix(lines[4], "sha256 ")
	if !validHex(e.sha, 64) {
		return nil, false
	}
	if !strings.HasPrefix(lines[5], "bytes ") {
		return nil, false
	}
	n, err := strconv.Atoi(strings.TrimPrefix(lines[5], "bytes "))
	if err != nil || n <= 0 {
		return nil, false
	}
	e.bytes = n
	return e, true
}

func validArchiveBytes(b []byte) bool {
	return len(b) >= len("!<arch>\n") && string(b[:len("!<arch>\n")]) == "!<arch>\n"
}

func validELFBytes(b []byte) bool {
	if len(b) < 4 {
		return false
	}
	if b[0] == 0x7f && b[1] == 'E' && b[2] == 'L' && b[3] == 'F' {
		return true
	}
	// The host end-to-end twin deliberately links a darwin product with the
	// same driver composition; accepting Mach-O keeps that test honest while
	// the live gate remains the ELF-format proof.
	macho := [][]byte{
		{0xcf, 0xfa, 0xed, 0xfe}, // MH_MAGIC_64, little-endian on disk
		{0xfe, 0xed, 0xfa, 0xcf}, // byte-swapped MH_MAGIC_64
		{0xce, 0xfa, 0xed, 0xfe}, // MH_MAGIC
		{0xfe, 0xed, 0xfa, 0xce}, // byte-swapped MH_MAGIC
	}
	for _, m := range macho {
		if string(b[:4]) == string(m) {
			return true
		}
	}
	return false
}

// cacheObjectPaths maps the 256-bit key into a depth- and component-safe
// base32hex path: two 13-byte directories plus a 26-byte final stem. Every
// component stays below the legacy 31-byte share row while the full 256 bits
// remain part of the object address.
func cacheObjectPaths(root, key string) (string, string) {
	if !validHex(key, 64) {
		return "", ""
	}
	name := cacheKeyName(key)
	dir := joinPath(joinPath(root, name[:13]), name[13:26])
	stem := joinPath(dir, name[26:])
	return stem + ".A", stem + ".M"
}

func validCacheNamePart(s string, n int) bool {
	if len(s) != n {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'v') {
			return false
		}
	}
	return true
}

func validHex(s string, n int) bool {
	if len(s) != n {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'f') {
			return false
		}
	}
	return true
}

// cacheKeyName renders raw SHA-256 bytes in RFC 4648 base32hex without
// padding. The implementation is local because encoding/base64 is outside
// the staged in-guest archive surface this driver must itself build with.
func cacheKeyName(hexkey string) string {
	raw, ok := hexDecode32(hexkey)
	if !ok {
		return ""
	}
	const alphabet = "0123456789abcdefghijklmnopqrstuv"
	outLen := (len(raw)*8 + 4) / 5
	out := make([]byte, outLen)
	for i := 0; i < outLen; i++ {
		bit := i * 5
		lo := byte(0)
		if bit/8+1 < len(raw) {
			lo = raw[bit/8+1]
		}
		window := uint16(raw[bit/8])<<8 | uint16(lo)
		shift := 11 - uint(bit%8)
		out[i] = alphabet[(window>>shift)&31]
	}
	return string(out)
}

func hexDecode32(s string) ([]byte, bool) {
	if !validHex(s, 64) {
		return nil, false
	}
	out := make([]byte, 32)
	for i := range out {
		out[i] = hexVal(s[2*i])<<4 | hexVal(s[2*i+1])
	}
	return out, true
}

func hexVal(c byte) byte {
	switch {
	case c >= '0' && c <= '9':
		return c - '0'
	default:
		return c - 'a' + 10
	}
}

func parentPath(path string) string {
	if i := strings.LastIndexByte(path, '/'); i >= 0 {
		return path[:i]
	}
	return "."
}

// removeTree removes a cache tree using the driver's paging directory seam;
// os.RemoveAll would descend through os.ReadDir, whose guest compatibility
// window is exactly what fs_list_virelai.go avoids.
func removeTree(path string) error {
	ents, err := dirEntries(path)
	if err != nil {
		if _, statErr := os.Stat(path); os.IsNotExist(statErr) {
			return nil // absent is already clean
		}
		if rmErr := os.Remove(path); rmErr != nil {
			if os.IsNotExist(rmErr) {
				return nil
			}
			return rmErr
		}
		return nil
	}
	for _, e := range ents {
		if e.name == "." || e.name == ".." {
			continue
		}
		p := joinPath(path, e.name)
		if e.isDir {
			if err := removeTree(p); err != nil {
				return err
			}
		} else if err := os.Remove(p); err != nil && !os.IsNotExist(err) {
			return err
		}
	}
	if err := os.Remove(path); err != nil && !os.IsNotExist(err) {
		return err
	}
	return nil
}

func writeCacheReceipt(workdir string, stats CacheStats, events []CacheEvent) {
	var b strings.Builder
	b.WriteString(cacheFormat + "\n")
	b.WriteString("hits=" + strconv.Itoa(stats.Hits) +
		" misses=" + strconv.Itoa(stats.Misses) +
		" rebuilds=" + strconv.Itoa(stats.Rebuilds) +
		" corrupt=" + strconv.Itoa(stats.Corrupt) +
		" evicted=" + strconv.Itoa(stats.Evicted) +
		" stores=" + strconv.Itoa(stats.Stores) + "\n")
	for _, e := range events {
		b.WriteString("event " + e.line() + "\n")
	}
	_ = atomicWriteFile(joinPath(workdir, "CACHE.TXT"), []byte(b.String()))
}
