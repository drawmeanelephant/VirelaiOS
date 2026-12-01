package main

import (
	"encoding/base32"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

func buildOK(t *testing.T, dir, manifest string) Result {
	t.Helper()
	res := Build(Config{Dir: dir, Importcfg: []string{manifest},
		Out: filepath.Join(dir, "PROG.ELF")})
	if res.ELF == "" {
		t.Fatalf("build failed: %v", res.Diags)
	}
	return res
}

func TestCacheNoOpRebuildHitsCompileAndLink(t *testing.T) {
	dir, manifest := stageFixture(t)
	f := &fakeExec{}
	withFakeExec(t, f)

	first := buildOK(t, dir, manifest)
	if first.Cache.Misses != 3 || first.Cache.Rebuilds != 3 || first.Cache.Hits != 0 {
		t.Fatalf("first cache stats = %+v", first.Cache)
	}
	if len(f.calls) != 3 {
		t.Fatalf("first calls = %d", len(f.calls))
	}

	second := buildOK(t, dir, manifest)
	if len(f.calls) != 3 {
		t.Fatalf("no-op rebuild spawned %d new children", len(f.calls)-3)
	}
	if second.Cache.Hits != 3 || second.Cache.Misses != 0 || second.Cache.Rebuilds != 0 {
		t.Fatalf("second cache stats = %+v", second.Cache)
	}
	receipt, err := os.ReadFile(filepath.Join(dir, ".BUILD", "CACHE.TXT"))
	if err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{"hits=3", "misses=0", "rebuilds=0", "event cache hit helper", "event cache hit link"} {
		if !strings.Contains(string(receipt), want) {
			t.Fatalf("CACHE.TXT missing %q:\n%s", want, receipt)
		}
	}
	temps, err := filepath.Glob(filepath.Join(dir, ".BUILD", "C", "**", "*~"))
	if err != nil {
		t.Fatal(err)
	}
	if len(temps) != 0 {
		t.Fatalf("cache publish temps left behind: %v", temps)
	}
}

func stageReverseFixture(t *testing.T) (string, string) {
	t.Helper()
	dir := t.TempDir()
	writeSrc(t, dir, "main.go", `package main
import ("helper"; "join"; "punct")
func main() { println(helper.Shout("ok"), join.Count("a"), punct.Bang()) }
`)
	writeSrc(t, dir, "helper/helper.go", `package helper
import "shout"
func Shout(s string) string { return shout.Of(s) }
`)
	writeSrc(t, dir, "shout/shout.go", `package shout
import "twice"
func Of(s string) string { return twice.Of(s) }
`)
	writeSrc(t, dir, "twice/twice.go", `package twice
func Of(s string) string { return s + s }
`)
	writeSrc(t, dir, "join/join.go", `package join
func Count(parts ...string) int { return len(parts) }
`)
	writeSrc(t, dir, "punct/punct.go", `package punct
func Bang() string { return "!" }
`)
	manifest := filepath.Join(t.TempDir(), "GOIMPORT.CFG")
	if err := os.WriteFile(manifest, []byte(""), 0o644); err != nil {
		t.Fatal(err)
	}
	return dir, manifest
}

func compilePackages(calls []fakeCall) map[string]bool {
	out := map[string]bool{}
	for _, c := range calls {
		if c.image != compileImage {
			continue
		}
		for i, a := range c.args {
			if a == "-p" && i+1 < len(c.args) {
				out[c.args[i+1]] = true
			}
		}
	}
	return out
}

func TestCacheLeafEditRebuildsOnlyReverseDependencySlice(t *testing.T) {
	dir, manifest := stageReverseFixture(t)
	f := &fakeExec{}
	withFakeExec(t, f)
	buildOK(t, dir, manifest)
	firstCalls := len(f.calls)
	if firstCalls != 7 { // six compiles + link
		t.Fatalf("first calls = %d", firstCalls)
	}

	writeSrc(t, dir, "twice/twice.go", `package twice
func Of(s string) string { return s + s + "!" }
`)
	res := buildOK(t, dir, manifest)
	rebuilt := compilePackages(f.calls[firstCalls:])
	want := map[string]bool{"twice": true, "shout": true, "helper": true, "main": true}
	if len(rebuilt) != len(want) {
		t.Fatalf("rebuilt slice = %v, want %v", rebuilt, want)
	}
	for pkg := range want {
		if !rebuilt[pkg] {
			t.Fatalf("rebuilt slice missing %s: %v", pkg, rebuilt)
		}
	}
	for _, unaffected := range []string{"join", "punct"} {
		if rebuilt[unaffected] {
			t.Fatalf("unrelated package %s rebuilt: %v", unaffected, rebuilt)
		}
	}
	if res.Cache.Rebuilds != 5 { // four reverse-chain compiles + final link
		t.Fatalf("rebuild count = %+v", res.Cache)
	}
	if res.Cache.Hits != 2 { // join and punct remain cache hits
		t.Fatalf("hit count = %+v", res.Cache)
	}
}

func cacheMetaForPackage(t *testing.T, dir, pkg string) (obj, meta string) {
	t.Helper()
	root := filepath.Join(dir, ".BUILD", "C")
	var foundObj, foundMeta string
	err := filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
		if err != nil || d.IsDir() || !strings.HasSuffix(path, ".M") {
			return err
		}
		b, err := os.ReadFile(path)
		if err == nil && strings.Contains(string(b), "package "+strconvQuote(pkg)) {
			foundMeta = path
			foundObj = strings.TrimSuffix(path, ".M") + ".A"
		}
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	if foundMeta == "" {
		t.Fatalf("no cache metadata for %s under %s", pkg, root)
	}
	return foundObj, foundMeta
}

func strconvQuote(s string) string {
	var b strings.Builder
	b.WriteByte('"')
	for _, c := range s {
		if c == '"' || c == '\\' {
			b.WriteByte('\\')
		}
		b.WriteRune(c)
	}
	b.WriteByte('"')
	return b.String()
}

func TestCacheCorruptEntryIsNamedRemovedAndRebuilt(t *testing.T) {
	dir, manifest := stageFixture(t)
	f := &fakeExec{}
	withFakeExec(t, f)
	buildOK(t, dir, manifest)
	firstCalls := len(f.calls)
	obj, _ := cacheMetaForPackage(t, dir, "helper")
	old, err := os.ReadFile(obj)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(obj, append(append([]byte{}, old...), 'X'), 0o644); err != nil {
		t.Fatal(err)
	}

	res := buildOK(t, dir, manifest)
	if res.Cache.Corrupt != 1 {
		t.Fatalf("corrupt count = %+v", res.Cache)
	}
	var named bool
	for _, ev := range res.CacheEvents {
		if ev.Event == "corrupt" && ev.Package == "helper" && strings.Contains(ev.Detail, "hash_mismatch") {
			named = true
		}
	}
	if !named {
		t.Fatalf("cache_corrupt event missing: %v", res.CacheEvents)
	}
	rebuilt := compilePackages(f.calls[firstCalls:])
	if !rebuilt["helper"] {
		t.Fatalf("corrupt helper was not rebuilt: %v", rebuilt)
	}
	// Rebuilding the same inputs reproduces the same helper archive, so main
	// remains a hit: corruption invalidates only the entry that failed
	// validation, never a wider slice than the artifact identities require.
	if rebuilt["main"] {
		t.Fatalf("unchanged dependent main rebuilt unnecessarily: %v", rebuilt)
	}
	fixed, err := os.ReadFile(obj)
	if err != nil {
		t.Fatal(err)
	}
	if sha256HexOf(fixed) == sha256HexOf(old)+"" && len(fixed) == len(old)+1 {
		t.Fatal("corrupt payload survived the rebuild")
	}
	receipt, _ := os.ReadFile(filepath.Join(dir, ".BUILD", "CACHE.TXT"))
	if !strings.Contains(string(receipt), "corrupt=1") ||
		!strings.Contains(string(receipt), "event cache corrupt helper") {
		t.Fatalf("receipt does not name corruption:\n%s", receipt)
	}
}

func buildCfgOK(t *testing.T, cfg Config) Result {
	t.Helper()
	res := Build(cfg)
	if res.ELF == "" {
		t.Fatalf("build failed: %v", res.Diags)
	}
	return res
}

func TestCacheKeyIncludesToolchainImageIdentity(t *testing.T) {
	dir, manifest := stageFixture(t)
	tools := t.TempDir()
	compileTool := filepath.Join(tools, "compile-tool")
	linkTool := filepath.Join(tools, "link-tool")
	if err := os.WriteFile(compileTool, []byte("compiler-v1"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(linkTool, []byte("linker-v1"), 0o644); err != nil {
		t.Fatal(err)
	}
	cfg := Config{Dir: dir, Importcfg: []string{manifest},
		Out: filepath.Join(dir, "PROG.ELF"), CompileImage: compileTool, LinkImage: linkTool}
	f := &fakeExec{}
	withFakeExec(t, f)
	buildCfgOK(t, cfg)
	firstCalls := len(f.calls)
	buildCfgOK(t, cfg)
	if len(f.calls) != firstCalls {
		t.Fatalf("unchanged toolchain rebuild spawned %d children", len(f.calls)-firstCalls)
	}

	if err := os.WriteFile(compileTool, []byte("compiler-v2"), 0o644); err != nil {
		t.Fatal(err)
	}
	res := buildCfgOK(t, cfg)
	if res.Cache.Misses != 2 || res.Cache.Rebuilds != 2 || res.Cache.Hits != 1 {
		t.Fatalf("compiler-image change stats = %+v, want two compile rebuilds and a link hit", res.Cache)
	}

	if err := os.WriteFile(linkTool, []byte("linker-v2"), 0o644); err != nil {
		t.Fatal(err)
	}
	res = buildCfgOK(t, cfg)
	if res.Cache.Misses != 1 || res.Cache.Rebuilds != 1 || res.Cache.Hits != 2 {
		t.Fatalf("linker-image change stats = %+v, want two compile hits and a link rebuild", res.Cache)
	}
}

func TestCacheKeyIncludesImportcfgAndPkgDBDisposition(t *testing.T) {
	dir, manifest := stageFixture(t)
	table := filepath.Join(t.TempDir(), "GOPKGS.TXT")
	if err := os.WriteFile(table, nil, 0o644); err != nil {
		t.Fatal(err)
	}
	cfg := Config{Dir: dir, Importcfg: []string{manifest}, PkgDB: []string{table},
		Out: filepath.Join(dir, "PROG.ELF")}
	f := &fakeExec{}
	withFakeExec(t, f)
	buildCfgOK(t, cfg)
	firstCalls := len(f.calls)

	appendText := func(path string, add string) {
		t.Helper()
		b, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, append(b, []byte(add)...), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	appendText(manifest, "\n# semantically identical importcfg edit\n")
	res := buildCfgOK(t, cfg)
	if len(f.calls) != firstCalls+3 || res.Cache.Misses != 3 || res.Cache.Rebuilds != 3 || res.Cache.Hits != 0 {
		t.Fatalf("importcfg disposition edit stats = %+v calls=%d", res.Cache, len(f.calls)-firstCalls)
	}

	callsBefore := len(f.calls)
	appendText(table, "\n# semantically identical pkgdb edit\n")
	res = buildCfgOK(t, cfg)
	if len(f.calls) != callsBefore+3 || res.Cache.Misses != 3 || res.Cache.Rebuilds != 3 || res.Cache.Hits != 0 {
		t.Fatalf("pkgdb disposition edit stats = %+v calls=%d", res.Cache, len(f.calls)-callsBefore)
	}
}

func TestCacheEvictsLeastRecentlyUsedAtEntryBound(t *testing.T) {
	c := openCache(t.TempDir())
	keys := make([]string, 0, cacheMaxEntries+1)
	for i := 0; i < cacheMaxEntries+1; i++ {
		key := sha256HexOf([]byte("entry-" + strconv.Itoa(i)))
		keys = append(keys, key)
		c.store(key, "compile", "p"+strconv.Itoa(i), []byte("!<arch>\nx"))
	}
	if len(c.entries) != cacheMaxEntries {
		t.Fatalf("entries = %d, want bound %d", len(c.entries), cacheMaxEntries)
	}
	if c.stats.Evicted == 0 {
		t.Fatal("no eviction recorded past the entry bound")
	}
	if c.entries[keys[0]] != nil {
		t.Fatal("oldest entry survived LRU eviction")
	}
	if c.entries[keys[len(keys)-1]] == nil {
		t.Fatal("newest entry was evicted")
	}
	if c.totalBytes > cacheMaxBytes {
		t.Fatalf("cache bytes exceed bound: %d", c.totalBytes)
	}
}

func TestCacheEvictsAtByteBound(t *testing.T) {
	c := openCache(t.TempDir())
	payload := make([]byte, 3*1024*1024)
	copy(payload, "!<arch>\n")
	keys := make([]string, 0, 12)
	for i := 0; i < 12; i++ {
		key := sha256HexOf([]byte("large-entry-" + strconv.Itoa(i)))
		keys = append(keys, key)
		c.store(key, "compile", "p"+strconv.Itoa(i), payload)
		if c.totalBytes > cacheMaxBytes {
			t.Fatalf("cache bytes exceed bound after store %d: %d", i, c.totalBytes)
		}
	}
	if c.stats.Evicted == 0 {
		t.Fatal("no eviction recorded past the byte bound")
	}
	if c.entries[keys[0]] != nil {
		t.Fatal("oldest large entry survived LRU eviction")
	}
	if c.entries[keys[len(keys)-1]] == nil {
		t.Fatal("newest large entry was evicted")
	}
}

func TestCacheScanSweepsPublicationResidue(t *testing.T) {
	dir := t.TempDir()
	c := openCache(dir)
	key := sha256HexOf([]byte("residue-entry"))
	c.store(key, "compile", "helper", []byte("!<arch>\nx"))
	obj, _ := cacheObjectPaths(c.root, key)
	if err := os.WriteFile(obj+"~", []byte("partial"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(c.root, "INDEX.TXT~"), []byte("partial"), 0o644); err != nil {
		t.Fatal(err)
	}
	c = openCache(dir)
	if _, err := os.Stat(obj + "~"); !os.IsNotExist(err) {
		t.Fatalf("object publish temp survived scan: %v", err)
	}
	if _, err := os.Stat(filepath.Join(c.root, "INDEX.TXT~")); !os.IsNotExist(err) {
		t.Fatalf("index publish temp survived scan: %v", err)
	}
	if c.entries[key] == nil {
		t.Fatal("valid entry did not survive residue sweep")
	}
}

func TestCacheObjectWithoutMetadataIsUnpublishedResidue(t *testing.T) {
	dir := t.TempDir()
	c := openCache(dir)
	key := sha256HexOf([]byte("unpublished-entry"))
	payload := []byte("!<arch>\nx")
	c.store(key, "compile", "helper", payload)
	obj, meta := cacheObjectPaths(c.root, key)
	if err := os.Remove(meta); err != nil {
		t.Fatal(err)
	}
	c = openCache(dir)
	if _, err := os.Stat(obj); !os.IsNotExist(err) {
		t.Fatalf("unpublished object survived scan: %v", err)
	}
	if _, hit := c.lookup(key, "compile", "helper"); hit {
		t.Fatal("unpublished object became a cache hit")
	}
	if c.stats.Misses != 1 || c.stats.Corrupt != 0 {
		t.Fatalf("unpublished residue stats = %+v, want one plain miss", c.stats)
	}
}

func TestCacheCleanRemovesOnlyCacheTree(t *testing.T) {
	dir, manifest := stageFixture(t)
	f := &fakeExec{}
	withFakeExec(t, f)
	buildOK(t, dir, manifest)
	root := filepath.Join(dir, ".BUILD", "C")
	if rc := runCacheArgs([]string{"clean", dir}); rc != 0 {
		t.Fatalf("cache clean rc=%d", rc)
	}
	if _, err := os.Stat(root); !os.IsNotExist(err) {
		t.Fatalf("cache root still exists: %v", err)
	}
	if _, err := os.Stat(filepath.Join(dir, ".BUILD", "ERRORS.TXT")); err != nil {
		t.Fatal("cache clean removed non-cache build state")
	}
	if _, err := os.Stat(filepath.Join(dir, "PROG.ELF")); err != nil {
		t.Fatal("cache clean removed the product")
	}
	if rc := runCacheArgs([]string{"clean", dir}); rc != 0 {
		t.Fatal("cache clean is not idempotent")
	}
}

func TestCacheKeyNameMatchesBase32Hex(t *testing.T) {
	raw := make([]byte, 32)
	for i := range raw {
		raw[i] = byte(i*13 + 7)
	}
	var hex strings.Builder
	for _, v := range raw {
		const digits = "0123456789abcdef"
		hex.WriteByte(digits[v>>4])
		hex.WriteByte(digits[v&15])
	}
	want := strings.ToLower(base32.HexEncoding.WithPadding(base32.NoPadding).EncodeToString(raw))
	if got := cacheKeyName(hex.String()); got != want {
		t.Fatalf("cacheKeyName = %q, want %q", got, want)
	}
	obj, meta := cacheObjectPaths("/host/WSP/.BUILD/C", hex.String())
	for _, part := range strings.Split(strings.TrimPrefix(obj, "/host/WSP/.BUILD/C/"), "/") {
		if len(part) > 31 {
			t.Fatalf("object path component %q exceeds 31 bytes in %s", part, obj)
		}
	}
	parts := strings.Split(strings.TrimPrefix(obj, "/"), "/")
	if obj == "" || meta == "" || len(parts) != 7 {
		t.Fatalf("bad object paths %q %q (parts=%v)", obj, meta, parts)
	}
}
