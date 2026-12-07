// write.go — the deterministic ADR 0063 writer: stored-only, no extras,
// comments, descriptors or ZIP64, fixed DOS epoch, entries sorted by final
// archive name before emission.
package zip

import (
	"encoding/binary"
	"hash/crc32"
	"sort"
	"strings"
)

// Input is one member in final archive-name form. Directory rows must carry a
// trailing slash and no payload. Callers own source expansion; this writer
// never walks a live filesystem itself.
type Input struct {
	Name string
	Data []byte
	Dir  bool
}

func put16(b []byte, v uint16) { binary.LittleEndian.PutUint16(b, v) }
func put32(b []byte, v uint32) { binary.LittleEndian.PutUint32(b, v) }

// Build emits one bounded archive. It validates the inputs against exactly
// the reader's acceptance contract, then parses the produced bytes as a final
// self-check before returning them.
func Build(inputs []Input) ([]byte, string) {
	if len(inputs) > MaxEntries {
		return nil, RefuseTooManyEntries
	}
	rows := append([]Input(nil), inputs...)
	var total uint64
	for _, in := range rows {
		if _, r := validateName(in.Name); r != "" {
			return nil, r
		}
		dir := strings.HasSuffix(in.Name, "/")
		if dir != in.Dir {
			return nil, RefuseMalformed
		}
		if dir {
			if len(in.Data) != 0 {
				return nil, RefuseMalformed
			}
		} else {
			if len(in.Data) > MaxEntryBytes {
				return nil, RefuseEntryTooLarge
			}
			total += uint64(len(in.Data))
			if total > MaxTotalBytes {
				return nil, RefuseTotalTooLarge
			}
		}
	}
	seenInput := make(map[string]bool)
	for _, in := range rows {
		key := foldKey(in.Name)
		if seenInput[key] {
			return nil, RefuseDuplicateName
		}
		seenInput[key] = true
	}

	// D7's writer shape: only empty directories are explicit. A directory row
	// with any member beneath it is redundant and is omitted; its descendants
	// still make every parent implicit in final-name order.
	nonempty := make(map[string]bool)
	for _, a := range rows {
		for _, b := range rows {
			if a.Dir && a.Name != b.Name && strings.HasPrefix(b.Name, a.Name) {
				nonempty[a.Name] = true
			}
		}
	}
	kept := rows[:0]
	for _, in := range rows {
		if in.Dir && nonempty[in.Name] {
			continue
		}
		kept = append(kept, in)
	}
	rows = kept
	sort.Slice(rows, func(i, j int) bool { return rows[i].Name < rows[j].Name })

	size := uint64(0)
	for _, in := range rows {
		size += locSize + uint64(len(in.Name)) + uint64(len(in.Data))
	}
	cdoff := size
	for _, in := range rows {
		size += cenSize + uint64(len(in.Name))
	}
	if size > MaxArchiveBytes {
		return nil, RefuseArchiveTooLarge
	}
	out := make([]byte, 0, int(size))
	type cent struct {
		in   Input
		off  uint32
		crc  uint32
		size uint32
	}
	cents := make([]cent, 0, len(rows))
	const flags = uint16(1 << 11)
	const dosTime = uint16(0)
	const dosDate = uint16((0 << 9) | (1 << 5) | 1) // 1980-01-01 00:00:00
	for _, in := range rows {
		c := cent{in: in, off: uint32(len(out)), crc: crc32.ChecksumIEEE(in.Data), size: uint32(len(in.Data))}
		h := make([]byte, locSize)
		put32(h, 0x04034b50)
		put16(h[4:], 10)
		put16(h[6:], flags)
		put16(h[8:], MethodStored)
		put16(h[10:], dosTime)
		put16(h[12:], dosDate)
		put32(h[14:], c.crc)
		put32(h[18:], c.size)
		put32(h[22:], c.size)
		put16(h[26:], uint16(len(in.Name)))
		out = append(out, h...)
		out = append(out, in.Name...)
		out = append(out, in.Data...)
		cents = append(cents, c)
	}
	if uint32(len(out)) != uint32(cdoff) {
		return nil, RefuseMalformed
	}
	for _, c := range cents {
		in := c.in
		h := make([]byte, cenSize)
		put32(h, 0x02014b50)
		put16(h[4:], 20) // version made by: informational, 2.0 feature floor
		put16(h[6:], 10) // version needed: stored + UTF-8 names
		put16(h[8:], flags)
		put16(h[10:], MethodStored)
		put16(h[12:], dosTime)
		put16(h[14:], dosDate)
		put32(h[16:], c.crc)
		put32(h[20:], c.size)
		put32(h[24:], c.size)
		put16(h[28:], uint16(len(in.Name)))
		put32(h[42:], c.off)
		out = append(out, h...)
		out = append(out, in.Name...)
	}
	e := make([]byte, eocdSize)
	put32(e, 0x06054b50)
	put16(e[8:], uint16(len(cents)))
	put16(e[10:], uint16(len(cents)))
	put32(e[12:], uint32(len(out)-int(cdoff)))
	put32(e[16:], uint32(cdoff))
	out = append(out, e...)
	a, r := Parse(out)
	if r != "" || a.Valid() != "" {
		return nil, RefuseMalformed
	}
	return out, ""
}
