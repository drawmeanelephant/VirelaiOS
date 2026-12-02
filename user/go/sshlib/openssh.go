package sshlib

// OpenSSH public-key line subset (issue #4003): strict RFC 4648 base64,
// ssh-ed25519 key blobs, exact known_hosts host entries, and wildcard-free
// authorized_keys lines. The #v1 hex readers stay in client.go / this
// file's legacy branch; these helpers are deliberately small because the
// guest runtime does not import encoding/base64.

const b64Alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"

var b64Reverse = func() [256]int16 {
	var tab [256]int16
	for i := range tab {
		tab[i] = -1
	}
	for i := 0; i < len(b64Alphabet); i++ {
		tab[b64Alphabet[i]] = int16(i)
	}
	return tab
}()

// EncodeBase64 renders standard-alphabet base64 with RFC 4648 padding.
func EncodeBase64(b []byte) string {
	if len(b) == 0 {
		return ""
	}
	out := make([]byte, 0, (len(b)+2)/3*4)
	for i := 0; i+3 <= len(b); i += 3 {
		n := uint32(b[i])<<16 | uint32(b[i+1])<<8 | uint32(b[i+2])
		out = append(out,
			b64Alphabet[n>>18],
			b64Alphabet[(n>>12)&63],
			b64Alphabet[(n>>6)&63],
			b64Alphabet[n&63],
		)
	}
	switch rem := len(b) % 3; rem {
	case 1:
		n := uint32(b[len(b)-1]) << 16
		out = append(out, b64Alphabet[n>>18], b64Alphabet[(n>>12)&63], '=', '=')
	case 2:
		n := uint32(b[len(b)-2])<<16 | uint32(b[len(b)-1])<<8
		out = append(out, b64Alphabet[n>>18], b64Alphabet[(n>>12)&63], b64Alphabet[(n>>6)&63], '=')
	}
	return string(out)
}

// DecodeBase64 is strict canonical base64: padding required when the input
// is not a multiple of three bytes, padding only at the tail, and zeroed
// trailing bits. OpenSSH key lines are canonical, so accepting non-canonical
// encodings would only widen the parser without improving interop.
func DecodeBase64(s string) ([]byte, bool) {
	if len(s) == 0 {
		return []byte{}, true
	}
	if len(s)%4 != 0 {
		return nil, false
	}
	out := make([]byte, 0, len(s)/4*3)
	for i := 0; i < len(s); i += 4 {
		var v [4]int16
		pad := 0
		for j := 0; j < 4; j++ {
			ch := s[i+j]
			if ch == '=' {
				if i+4 != len(s) || j < 2 || pad >= 2 {
					return nil, false
				}
				pad++
				v[j] = 0
				continue
			}
			if pad != 0 {
				return nil, false
			}
			val := b64Reverse[ch]
			if val < 0 {
				return nil, false
			}
			v[j] = val
		}
		if pad == 1 && v[2]&3 != 0 {
			return nil, false
		}
		if pad == 2 && v[1]&15 != 0 {
			return nil, false
		}
		n := uint32(v[0])<<18 | uint32(v[1])<<12 | uint32(v[2])<<6 | uint32(v[3])
		switch pad {
		case 0:
			out = append(out, byte(n>>16), byte(n>>8), byte(n))
		case 1:
			out = append(out, byte(n>>16), byte(n>>8))
		case 2:
			out = append(out, byte(n>>16))
		default:
			return nil, false
		}
	}
	return out, true
}

func splitFields(line string) []string {
	var out []string
	start := -1
	for i := 0; i <= len(line); i++ {
		sep := i == len(line) || line[i] == ' ' || line[i] == '\t'
		if !sep && start < 0 {
			start = i
		}
		if sep && start >= 0 {
			out = append(out, line[start:i])
			start = -1
		}
	}
	return out
}

func ed25519PublicFromBase64(text string) ([32]byte, bool) {
	var zero [32]byte
	blob, ok := DecodeBase64(text)
	if !ok {
		return zero, false
	}
	return parseEd25519Blob(blob)
}

func openSSHKeyBlob(pub [32]byte) []byte {
	var w Writer
	w.StrS(AlgoEd25519)
	w.Str(pub[:])
	return w.B
}

// FormatAuthorizedKeyLine renders the plain OpenSSH authorized_keys subset:
// algorithm, canonical base64 key blob, no options and no comment.
func FormatAuthorizedKeyLine(pub [32]byte) string {
	return AlgoEd25519 + " " + EncodeBase64(openSSHKeyBlob(pub))
}

// FormatKnownHostLine renders the exact-host known_hosts subset. Port 22 is
// the OpenSSH default and is unbracketed; every other port uses [host]:port.
func FormatKnownHostLine(host string, port uint16, pub [32]byte) string {
	pattern := host
	if port != 22 {
		pattern = "[" + host + "]:" + itoaPort(port)
	}
	return pattern + " " + FormatAuthorizedKeyLine(pub)
}

func keyAlgorithmToken(tok string) bool {
	if tok == AlgoEd25519 || tok == "ssh-rsa" || tok == "ssh-dss" {
		return true
	}
	if len(tok) >= 6 && tok[:6] == "ecdsa-" {
		return true
	}
	if len(tok) >= 3 && tok[:3] == "sk-" {
		return true
	}
	if len(tok) >= 5 && tok[:5] == "rsa2-" {
		return true
	}
	return false
}

func parseDecimalPort(s string) (uint16, bool) {
	if s == "" || len(s) > 5 {
		return 0, false
	}
	v := 0
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
		v = v*10 + int(s[i]-'0')
		if v > 65535 {
			return 0, false
		}
	}
	return uint16(v), true
}

// exactHostList reports whether every comma-separated pattern is in the
// supported exact subset. Hashed hosts, negation and wildcards are valid
// OpenSSH but outside this subset; lines containing them are ignored rather
// than misinterpreted. The second result is false for a malformed list.
func exactHostList(list string) ([]string, bool) {
	if list == "" {
		return nil, false
	}
	var patterns []string
	start := 0
	for i := 0; i <= len(list); i++ {
		if i != len(list) && list[i] != ',' {
			continue
		}
		p := list[start:i]
		start = i + 1
		if p == "" {
			return nil, false
		}
		if p[0] == '|' || p[0] == '!' {
			return nil, true
		}
		wild := false
		for j := 0; j < len(p); j++ {
			if p[j] == '*' || p[j] == '?' {
				wild = true
				break
			}
		}
		if wild {
			return nil, true
		}
		if p[0] == '[' {
			end := indexByteStr(p, ']')
			if end <= 1 || end+1 >= len(p) || p[end+1] != ':' {
				return nil, false
			}
			if _, ok := parseDecimalPort(p[end+2:]); !ok {
				return nil, false
			}
		}
		patterns = append(patterns, p)
	}
	return patterns, true
}

func hostPatternMatches(pattern, host string, port uint16) bool {
	if pattern == "" {
		return false
	}
	if pattern[0] == '[' {
		end := indexByteStr(pattern, ']')
		if end <= 1 || end+2 > len(pattern) {
			return false
		}
		p, ok := parseDecimalPort(pattern[end+2:])
		return ok && pattern[1:end] == host && p == port
	}
	return pattern == host && port == 22
}

// parseKnownHostsOpenSSH reads exact-host, unhashed OpenSSH lines. Lines for
// other key algorithms and unsupported host-pattern constructs are ignored;
// a structurally malformed ssh-ed25519 line or conflicting pins fail the
// whole file closed.
func parseKnownHostsOpenSSH(lines []string, host string, port uint16) (pin [32]byte, found, ok bool) {
	for _, line := range lines {
		if line == "" || line[0] == '#' {
			continue
		}
		if line[0] == '@' {
			return pin, false, false
		}
		fields := splitFields(line)
		if len(fields) < 3 || !keyAlgorithmToken(fields[1]) {
			return pin, false, false
		}
		if fields[1] != AlgoEd25519 {
			continue
		}
		patterns, valid := exactHostList(fields[0])
		if !valid {
			return pin, false, false
		}
		if len(patterns) == 0 {
			continue
		}
		pub, keyOK := ed25519PublicFromBase64(fields[2])
		if !keyOK {
			return pin, false, false
		}
		matched := false
		for _, pattern := range patterns {
			if hostPatternMatches(pattern, host, port) {
				matched = true
				break
			}
		}
		if !matched {
			continue
		}
		if found && pin != pub {
			return pin, false, false
		}
		pin = pub
		found = true
	}
	return pin, found, true
}

// parseAuthorizedKeysOpenSSH reads wildcard-free OpenSSH authorized_keys
// lines. A standard line carries no user field, so an accepted key is a
// wildcard AuthKey (User == ""), matching Server.keyAllowed's existing
// semantics. Options are outside the subset and fail the file closed rather
// than being silently ignored.
func parseAuthorizedKeysOpenSSH(lines []string) ([]AuthKey, bool) {
	var keys []AuthKey
	for _, line := range lines {
		if line == "" || line[0] == '#' {
			continue
		}
		fields := splitFields(line)
		if len(fields) < 2 || !keyAlgorithmToken(fields[0]) {
			return nil, false
		}
		if fields[0] != AlgoEd25519 {
			continue
		}
		pub, ok := ed25519PublicFromBase64(fields[1])
		if !ok {
			return nil, false
		}
		keys = append(keys, AuthKey{Pub: pub})
	}
	return keys, len(keys) > 0
}

// ParseAuthorizedKeys accepts either the bounded OpenSSH subset or the
// legacy #v1 hex file. The legacy form remains exact:
// user<TAB>ssh-ed25519<TAB><64-hex>.
func ParseAuthorizedKeys(body string) ([]AuthKey, bool) {
	lines := splitLines(body)
	if len(lines) == 0 {
		return nil, false
	}
	if lines[0] != "#v1" {
		return parseAuthorizedKeysOpenSSH(lines)
	}
	var keys []AuthKey
	for _, line := range lines[1:] {
		if line == "" || line[0] == '#' {
			continue
		}
		user, algo, hexKey, ok := split3Fields(line)
		if !ok || algo != AlgoEd25519 {
			return nil, false
		}
		pub, ok := ParseHex32(hexKey)
		if !ok {
			return nil, false
		}
		keys = append(keys, AuthKey{User: user, Pub: pub})
	}
	return keys, len(keys) > 0
}

func split3Fields(line string) (a, b, c string, ok bool) {
	i := indexByteStr(line, '\t')
	if i < 0 {
		return "", "", "", false
	}
	j := indexByteStr(line[i+1:], '\t')
	if j < 0 {
		return "", "", "", false
	}
	j += i + 1
	return line[:i], line[i+1 : j], line[j+1:], true
}
