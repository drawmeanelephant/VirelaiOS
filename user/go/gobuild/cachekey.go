package main

import (
	"sort"
	"strconv"
	"strings"
)

// buildCacheContext owns the identity inputs one build hashes. File hashes
// are memoized per build only; a new Build re-reads and re-hashes them, which
// is what makes external edits visible without trusting timestamps.
type buildCacheContext struct {
	cfg         Config
	cache       *pkgCache
	compileID   string
	linkID      string
	disposition string
	fileHashes  map[string]string
	localHashes map[string]string // local import path -> payload sha256
}

func newBuildCacheContext(cfg Config) *buildCacheContext {
	bc := &buildCacheContext{
		cfg:        cfg,
		cache:      openCache(cfg.WorkDir),
		fileHashes: map[string]string{},
		// localHashes is filled as dependency-order compilation/materialization
		// proceeds; a package key therefore always sees its dependencies' real
		// output identities, never stale workdir names.
		localHashes: map[string]string{},
	}
	bc.disposition = bc.inputDisposition()
	bc.compileID = bc.toolIdentity(cfg.CompileImage)
	bc.linkID = bc.toolIdentity(cfg.LinkImage)
	return bc
}

func (bc *buildCacheContext) hashFileOK(path string) (string, bool) {
	if h, ok := bc.fileHashes[path]; ok {
		return h, h != "missing"
	}
	h, ok := sha256File(path)
	if !ok {
		bc.fileHashes[path] = "missing"
		return "", false
	}
	bc.fileHashes[path] = h
	return h, true
}

func (bc *buildCacheContext) hashFile(path string) string {
	h, ok := bc.hashFileOK(path)
	if !ok {
		return "missing"
	}
	return h
}

// inputDisposition is the cache-key form of the importcfg/pkgdb inputs. It is
// deliberately conservative: content changes anywhere in those disposition
// files invalidate the compile/link keys even when a particular package would
// not resolve differently. Correctness first; unused rows are cheap compared
// with a stale object.
func (bc *buildCacheContext) inputDisposition() string {
	var b strings.Builder
	b.WriteString("disposition-v1\n")
	writeInputs := func(kind string, paths []string) {
		b.WriteString(kind + " count=" + strconv.Itoa(len(paths)) + "\n")
		for i, p := range paths {
			b.WriteString(kind + " " + strconv.Itoa(i) + " " + strconv.Quote(p) +
				" " + bc.hashFile(p) + "\n")
		}
	}
	writeInputs("importcfg", bc.cfg.Importcfg)
	writeInputs("pkgdb", bc.cfg.PkgDB)
	return sha256HexOf([]byte(b.String()))
}

// toolIdentity binds a cache key to the image that produced it. Bare guest
// images are exec-resolved at the share root, so /host/<name> is the content
// candidate; when no bytes are readable (host fake-exec tests) the stable
// image spelling is still part of the key, but the live guest path is always
// content-hashed.
func (bc *buildCacheContext) toolIdentity(image string) string {
	candidates := []string{image}
	if !strings.Contains(image, "/") {
		candidates = append(candidates, "/host/"+image)
	}
	for _, p := range candidates {
		if h, ok := bc.hashFileOK(p); ok {
			return strconv.Quote(image) + " sha256=" + h
		}
	}
	return strconv.Quote(image) + " unreadable"
}

// compileKey canonicalizes every input cmd/compile can observe. Dependency
// identity is the dependency archive's payload hash: conservative versus an
// export-data-only hash (object-only differences also rebuild importers) but
// never stale. Source rows carry both selection (the exact file list) and
// content identity.
func (bc *buildCacheContext) compileKey(g *Graph, pkg *Package, importcfgBytes []byte) string {
	var b strings.Builder
	b.WriteString(cacheFormat + "\n")
	b.WriteString("kind compile\n")
	b.WriteString("package " + strconv.Quote(pkg.Path) + "\n")
	b.WriteString("compiler " + bc.compileID + "\n")
	b.WriteString("disposition " + bc.disposition + "\n")
	for _, f := range pkg.Files {
		b.WriteString("source " + strconv.Quote(f) + " " + bc.hashFile(f) + "\n")
	}
	for _, imp := range pkg.Imports {
		dep := g.Packages[imp.Path]
		if dep == nil {
			b.WriteString("dep " + strconv.Quote(imp.Path) + " intrinsic\n")
			continue
		}
		if dep.Local {
			h := bc.localHashes[dep.Path]
			if h == "" {
				h = bc.hashFile(archivePath(bc.cfg.WorkDir, dep.Stem))
			}
			b.WriteString("dep " + strconv.Quote(dep.Path) + " local " + h + "\n")
		} else {
			b.WriteString("dep " + strconv.Quote(dep.Path) + " archive " +
				strconv.Quote(dep.Archive) + " " + bc.hashFile(dep.Archive) + "\n")
		}
	}
	b.WriteString("compile_importcfg " + sha256HexOf(importcfgBytes) + "\n")
	return sha256HexOf([]byte(b.String()))
}

// linkKey covers the linker image, the exact generated link importcfg, every
// local archive payload, and the staged archive payloads the linker can reach
// through that importcfg. The output path is not an input: identical inputs
// produce the same link artifact regardless of where it is published.
func (bc *buildCacheContext) linkKey(g *Graph, archives map[string]string, linkcfgBytes []byte) string {
	var b strings.Builder
	b.WriteString(cacheFormat + "\n")
	b.WriteString("kind link\n")
	b.WriteString("linker " + bc.linkID + "\n")
	b.WriteString("disposition " + bc.disposition + "\n")
	b.WriteString("link_importcfg " + sha256HexOf(linkcfgBytes) + "\n")
	var staged []string
	for p := range archives {
		staged = append(staged, p)
	}
	sort.Strings(staged)
	for _, p := range staged {
		b.WriteString("staged " + strconv.Quote(p) + " " + strconv.Quote(archives[p]) +
			" " + bc.hashFile(archives[p]) + "\n")
	}
	var locals []string
	for p, pkg := range g.Packages {
		if pkg.Local {
			locals = append(locals, p)
		}
	}
	sort.Strings(locals)
	for _, p := range locals {
		pkg := g.Packages[p]
		h := bc.localHashes[p]
		if h == "" {
			h = bc.hashFile(archivePath(bc.cfg.WorkDir, pkg.Stem))
		}
		b.WriteString("local " + strconv.Quote(p) + " " + h + "\n")
	}
	return sha256HexOf([]byte(b.String()))
}

// materialize publishes payload at path, but avoids a rewrite when the file
// already carries exactly those bytes. Hash comparison is enough here because
// the payload itself was hash-validated at lookup time.
func materializeArtifact(path string, payload []byte) error {
	if old, err := readFile(path); err == nil && len(old) == len(payload) &&
		sha256HexOf(old) == sha256HexOf(payload) {
		return nil
	}
	return atomicWriteFile(path, payload)
}
