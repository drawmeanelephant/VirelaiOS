package flintstore

import (
	"strings"
	"testing"

	"virelai/sshlib"
)

func TestManifestCanonicalShapeAndSignature(t *testing.T) {
	blob := strings.Repeat("b", 64)
	m := Manifest{
		Stream: "0199de2d-dc00-7000-8000-000000000010",
		Change: "0199de2d-dc00-7000-8000-000000000100",
		Files:  []ManifestFile{{Path: "src/main.zig", Blob: &blob, Bytes: 7, Mode: 644}},
	}
	seed, ok := sshlib.ParseHex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
	if !ok || len(seed) != 32 {
		t.Fatal("bad RFC 8032 seed fixture")
	}
	if err := SignManifestWithSeed(&m, seed); err != nil {
		t.Fatal(err)
	}
	if m.Author != "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a" {
		t.Fatalf("author=%s", m.Author)
	}
	msg, err := ManifestSigMsg(&m)
	if err != nil {
		t.Fatal(err)
	}
	wantPrefix := "flint-manifest-v1\n{\"stream\":\"0199de2d-dc00-7000-8000-000000000010\",\"change\":\"0199de2d-dc00-7000-8000-000000000100\",\"author\":\"d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a\",\"files\":[{\"path\":\"src/main.zig\",\"blob\":\"" + blob + "\",\"bytes\":7,\"mode\":644}]}"
	if string(msg) != wantPrefix {
		t.Fatalf("canonical preimage mismatch:\n%s", msg)
	}
	if !VerifyManifestSig(&m) {
		t.Fatal("signature did not verify")
	}
	m.Files[0].Bytes = 8
	if VerifyManifestSig(&m) {
		t.Fatal("mutated inventory verified")
	}
}

func TestParseManifestRejectsBadInventoryShape(t *testing.T) {
	goodBlob := strings.Repeat("a", 64)
	base := `"stream":"0199de2d-dc00-7000-8000-000000000010","change":"0199de2d-dc00-7000-8000-000000000100","author":"` + strings.Repeat("d", 64) + `","files":[`
	for _, files := range []string{
		`{"path":"b","blob":"` + goodBlob + `","bytes":1,"mode":644},{"path":"a","blob":"` + goodBlob + `","bytes":1,"mode":644}`,
		`{"path":"a","blob":"` + goodBlob + `","bytes":1,"mode":644,"reason":"too_large"}`,
		`{"path":"a","bytes":1,"mode":644,"reason":"unsupported"}`,
		`{"path":"a","blob":null,"mode":644,"reason":"unsupported"}`,
		`{"path":"a","blob":null,"bytes":1,"reason":"unsupported"}`,
		`{"path":"a","blob":null,"bytes":1,"mode":644}`,
		`{"path":"../a","blob":null,"bytes":1,"mode":644,"reason":"unsupported"}`,
	} {
		line := []byte(`{` + base + files + `],"sig":"` + strings.Repeat("0", 128) + `"}`)
		if _, err := ParseManifestLine(line); err == nil {
			t.Fatalf("invalid manifest accepted: %s", line)
		}
	}
}
