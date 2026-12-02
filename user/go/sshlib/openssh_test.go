package sshlib

import "testing"

const (
	test1PubHex     = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
	test2PubHex     = "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c"
	test1OpenSSHKey = "AAAAC3NzaC1lZDI1NTE5AAAAINdamAGCsQq31Uv+08lkBzoO4XLz2qYjJa8CGmj3B1Ea"
	test2OpenSSHKey = "AAAAC3NzaC1lZDI1NTE5AAAAID1AF8PoQ4lakrcKp00bfrycmCzPLsSWjMDNVfEq9GYM"
)

func mustPub(t *testing.T, hexText string) [32]byte {
	t.Helper()
	pub, ok := ParseHex32(hexText)
	if !ok {
		t.Fatal("bad test pubkey hex")
	}
	return pub
}

func TestBase64OpenSSHFixture(t *testing.T) {
	pub := mustPub(t, test1PubHex)
	blob := openSSHKeyBlob(pub)
	if got := EncodeBase64(blob); got != test1OpenSSHKey {
		t.Fatalf("encode = %q want %q", got, test1OpenSSHKey)
	}
	decoded, ok := DecodeBase64(test1OpenSSHKey)
	if !ok || len(decoded) != len(blob) {
		t.Fatalf("decode ok=%v len=%d", ok, len(decoded))
	}
	for i := range blob {
		if decoded[i] != blob[i] {
			t.Fatal("decode bytes differ")
		}
	}
	for _, bad := range []string{"AAAA", "AAA", "A=AA", "AA=A", "AB==", "////===="} {
		if _, ok := DecodeBase64(bad); ok && bad != "AAAA" {
			t.Fatalf("non-canonical/base malformed %q accepted", bad)
		}
	}
}

func TestParseKnownHostsOpenSSH(t *testing.T) {
	pub1 := mustPub(t, test1PubHex)
	pub2 := mustPub(t, test2PubHex)
	line1 := FormatKnownHostLine("10.0.0.2", 2222, pub1)
	if line1 != "[10.0.0.2]:2222 ssh-ed25519 "+test1OpenSSHKey {
		t.Fatalf("formatted line = %q", line1)
	}
	body := "# ordinary OpenSSH comment\n" +
		"10.0.0.3 ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQC7 ignored-rsa\n" +
		"|1|hashed ssh-ed25519 malformed-but-irrelevant\n" +
		line1 + " host comment\n" +
		"other.example,10.0.0.4 ssh-ed25519 " + test2OpenSSHKey + "\n"
	pin, found, ok := ParseKnownHosts(body, "10.0.0.2", 2222)
	if !ok || !found || pin != pub1 {
		t.Fatalf("pin=%x found=%v ok=%v", pin, found, ok)
	}
	pin, found, ok = ParseKnownHosts(body, "10.0.0.4", 22)
	if !ok || !found || pin != pub2 {
		t.Fatalf("comma/default-pin=%x found=%v ok=%v", pin, found, ok)
	}
	if _, found, ok := ParseKnownHosts(body, "10.0.0.4", 2222); !ok || found {
		t.Fatal("unbracketed comma host matched a non-default port")
	}
}

func TestParseKnownHostsOpenSSHMalformedAndUnsupported(t *testing.T) {
	pub := mustPub(t, test1PubHex)
	good := FormatKnownHostLine("10.0.0.2", 22, pub)
	if _, found, ok := ParseKnownHosts(good+"\n", "10.0.0.2", 22); !ok || !found {
		t.Fatal("writer fixture did not parse")
	}
	for name, body := range map[string]string{
		"missing fields": "10.0.0.2 ssh-ed25519\n",
		"bad base64":     "10.0.0.2 ssh-ed25519 @@==\n",
		"bad blob":       "10.0.0.2 ssh-ed25519 AAAA\n",
		"bad bracket":    "[10.0.0.2 ssh-ed25519 " + test1OpenSSHKey + "\n",
		"marker":         "@cert-authority 10.0.0.2 ssh-ed25519 " + test1OpenSSHKey + "\n",
	} {
		if _, _, ok := ParseKnownHosts(body, "10.0.0.2", 22); ok {
			t.Fatalf("%s accepted", name)
		}
	}
	wildcard := "*.example ssh-ed25519 " + test1OpenSSHKey + "\n"
	if _, found, ok := ParseKnownHosts(wildcard, "www.example", 22); !ok || found {
		t.Fatal("wildcard host was not ignored as an unsupported non-match")
	}
	// Conflicting exact pins for the same host fail closed.
	pub2 := mustPub(t, test2PubHex)
	conflict := good + "\n" + FormatKnownHostLine("10.0.0.2", 22, pub2) + "\n"
	if _, _, ok := ParseKnownHosts(conflict, "10.0.0.2", 22); ok {
		t.Fatal("conflicting pins accepted")
	}
}

func TestParseAuthorizedKeysOpenSSHAndLegacy(t *testing.T) {
	pub1 := mustPub(t, test1PubHex)
	pub2 := mustPub(t, test2PubHex)
	standard := "# comment\n" +
		"ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQC7 ignored\n" +
		FormatAuthorizedKeyLine(pub1) + " alice@example\n" +
		FormatAuthorizedKeyLine(pub2) + "\n"
	keys, ok := ParseAuthorizedKeys(standard)
	if !ok || len(keys) != 2 {
		t.Fatalf("keys=%d ok=%v", len(keys), ok)
	}
	if keys[0].User != "" || keys[0].Pub != pub1 || keys[1].Pub != pub2 {
		t.Fatalf("keys=%+v", keys)
	}
	if got := FormatAuthorizedKeyLine(pub1); got != "ssh-ed25519 "+test1OpenSSHKey {
		t.Fatalf("authorized writer = %q", got)
	}

	legacy := "#v1\nalice\tssh-ed25519\t" + test1PubHex + "\n"
	keys, ok = ParseAuthorizedKeys(legacy)
	if !ok || len(keys) != 1 || keys[0].User != "alice" || keys[0].Pub != pub1 {
		t.Fatalf("legacy keys=%+v ok=%v", keys, ok)
	}

	for name, body := range map[string]string{
		"malformed":  "ssh-ed25519 @@==\n",
		"bad fields": "ssh-ed25519\n",
		"options":    "no-pty ssh-ed25519 " + test1OpenSSHKey + "\n",
	} {
		if _, ok := ParseAuthorizedKeys(body); ok {
			t.Fatalf("%s accepted", name)
		}
	}
}
