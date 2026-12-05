package main

import (
	"bytes"
	"encoding/binary"

	"virelai/svcmanifest"
	"virelai/vi"
)

const (
	admissionELFHeaderWindow = 16 * 1024
	admissionELFLoadMax      = 32 * 1024 * 1024
	admissionELFMapMax       = 64 * 1024 * 1024
	admissionELFMaxSegments  = 3
	admissionELFTextBase     = 0x0040_0000
	admissionELFGapBaseMax   = 0x1000_0000
	admissionELFArgEnvBytes  = 4096
	admissionELFPageBytes    = 4096
	admissionELFTableBytes   = 2 * 1024 * 1024
	admissionELFLibPages     = 128
	admissionELFLibVA        = 0x0100_0000
)

const (
	admissionELFClass32  = 1
	admissionELFClass64  = 2
	admissionELFDataLE   = 1
	admissionELFMachine  = 0xb7
	admissionELFPTLoad   = 1
	admissionELFPTInterp = 3
	admissionELFPFWrite  = 2
)

type admissionELFImage struct {
	memoryPages       uint64
	tableSlots        uint64
	eagerPages        uint64
	initialTableSlots uint64
}

type admissionELFSegment struct {
	offset uint64
	vaddr  uint64
	filesz uint64
	memsz  uint64
	flags  uint32
}

type admissionELFHeader struct {
	segments  [admissionELFMaxSegments]admissionELFSegment
	count     int
	interp    string
	hasInterp bool
	gap       bool
}

func readAdmissionELFHead(name string) ([]byte, bool) {
	h, rc := vi.FileOpen("/host/"+name, vi.ModeRead)
	if rc < 0 {
		return nil, false
	}
	defer vi.FileClose(uint32(h))
	var head [admissionELFHeaderWindow]byte
	done := 0
	for done < len(head) {
		n, rr := vi.FileRead(uint32(h), head[done:])
		if rr < 0 {
			return nil, false
		}
		if n == 0 {
			break
		}
		done += n
	}
	return head[:done], true
}

func admissionLE16(b []byte, off uint64) uint16 { return binary.LittleEndian.Uint16(b[off:]) }
func admissionLE32(b []byte, off uint64) uint32 { return binary.LittleEndian.Uint32(b[off:]) }
func admissionLE64(b []byte, off uint64) uint64 { return binary.LittleEndian.Uint64(b[off:]) }

func admissionAlignUpPages(bytes uint64) uint64 {
	return (bytes + admissionELFPageBytes - 1) / admissionELFPageBytes
}

func admissionTableSlotRange(slots map[uint64]bool, start, bytes uint64) {
	if bytes == 0 {
		return
	}
	first := start / admissionELFTableBytes
	last := (start + bytes - 1) / admissionELFTableBytes
	for slot := first; slot <= last; slot++ {
		slots[slot] = true
	}
}

func parseAdmissionELF(head []byte, fixedBase bool) (admissionELFHeader, bool) {
	var out admissionELFHeader
	if len(head) < 16 || head[0] != 0x7f || head[1] != 'E' || head[2] != 'L' || head[3] != 'F' {
		return out, false
	}
	class := head[4]
	if class != admissionELFClass32 && class != admissionELFClass64 || head[5] != admissionELFDataLE {
		return out, false
	}
	var entry, phoff uint64
	var phnum, phentsize uint16
	if class == admissionELFClass32 {
		if len(head) < 52 {
			return out, false
		}
		entry = uint64(admissionLE32(head, 24))
		phoff = uint64(admissionLE32(head, 28))
		phentsize = admissionLE16(head, 42)
		phnum = admissionLE16(head, 44)
		if phentsize != 32 {
			return out, false
		}
	} else {
		if len(head) < 64 {
			return out, false
		}
		entry = admissionLE64(head, 24)
		phoff = admissionLE64(head, 32)
		phentsize = admissionLE16(head, 54)
		phnum = admissionLE16(head, 56)
		if phentsize != 56 {
			return out, false
		}
	}
	if admissionLE16(head, 18) != admissionELFMachine || phnum == 0 {
		return out, false
	}
	tableBytes := uint64(phnum) * uint64(phentsize)
	if phoff > uint64(len(head)) || tableBytes > uint64(len(head))-phoff {
		return out, false
	}

	for i := 0; i < int(phnum); i++ {
		rec := phoff + uint64(i)*uint64(phentsize)
		typ := admissionLE32(head, rec)
		if typ == admissionELFPTInterp {
			var off, size uint64
			if class == admissionELFClass32 {
				off = uint64(admissionLE32(head, rec+4))
				size = uint64(admissionLE32(head, rec+16))
			} else {
				off = admissionLE64(head, rec+8)
				size = admissionLE64(head, rec+32)
			}
			out.hasInterp = true
			if off <= uint64(len(head)) && size <= uint64(len(head))-off && size > 0 {
				raw := head[off : off+size]
				if nul := bytes.IndexByte(raw, 0); nul >= 0 {
					raw = raw[:nul]
				}
				out.interp = string(raw)
			}
			continue
		}
		if typ != admissionELFPTLoad {
			continue
		}
		if out.count == admissionELFMaxSegments {
			return out, false
		}
		if class == admissionELFClass32 {
			out.segments[out.count] = admissionELFSegment{
				offset: uint64(admissionLE32(head, rec+4)),
				vaddr:  uint64(admissionLE32(head, rec+8)),
				filesz: uint64(admissionLE32(head, rec+16)),
				memsz:  uint64(admissionLE32(head, rec+20)),
				flags:  admissionLE32(head, rec+24),
			}
		} else {
			out.segments[out.count] = admissionELFSegment{
				flags:  admissionLE32(head, rec+4),
				offset: admissionLE64(head, rec+8),
				vaddr:  admissionLE64(head, rec+16),
				filesz: admissionLE64(head, rec+32),
				memsz:  admissionLE64(head, rec+40),
			}
		}
		out.count++
	}
	if out.count == 0 {
		return out, false
	}

	var totalFile, totalMap uint64
	for _, seg := range out.segments[:out.count] {
		if seg.memsz < seg.filesz || seg.filesz > admissionELFLoadMax-totalFile ||
			seg.memsz > admissionELFMapMax-totalMap {
			return out, false
		}
		totalFile += seg.filesz
		totalMap += seg.memsz
	}
	if out.segments[0].flags&admissionELFPFWrite != 0 ||
		out.count == 2 && out.segments[1].flags&admissionELFPFWrite == 0 {
		return out, false
	}
	prevFileEnd := uint64(0)
	for _, seg := range out.segments[:out.count] {
		if seg.offset < prevFileEnd || seg.filesz > ^uint64(0)-seg.offset {
			return out, false
		}
		prevFileEnd = seg.offset + seg.filesz
	}

	gap := fixedBase && out.segments[0].vaddr != admissionELFTextBase
	for i := 1; i < out.count; i++ {
		prevEnd := out.segments[i-1].vaddr + out.segments[i-1].memsz
		if out.segments[i].vaddr == prevEnd {
			continue
		}
		if out.segments[i].vaddr < prevEnd || out.segments[i].vaddr&(admissionELFPageBytes-1) != 0 {
			return out, false
		}
		gap = true
	}
	out.gap = gap
	if gap {
		if out.segments[0].vaddr&(admissionELFPageBytes-1) != 0 || out.segments[0].vaddr < admissionELFPageBytes {
			return out, false
		}
		for i, seg := range out.segments[:out.count] {
			if seg.vaddr >= admissionELFGapBaseMax || seg.memsz > admissionELFGapBaseMax-seg.vaddr {
				return out, false
			}
			if i > 0 {
				writable := seg.flags&admissionELFPFWrite != 0
				if i == out.count-1 {
					if !writable {
						return out, false
					}
				} else if writable {
					return out, false
				}
			}
		}
	}
	if !fixedBase {
		if out.segments[0].vaddr&(admissionELFPageBytes-1) != 0 || out.segments[0].vaddr < admissionELFPageBytes {
			return out, false
		}
		prevEnd := uint64(0)
		for _, seg := range out.segments[:out.count] {
			if seg.vaddr&(admissionELFPageBytes-1) != 0 || seg.vaddr < prevEnd ||
				seg.vaddr >= admissionELFGapBaseMax || seg.memsz > admissionELFGapBaseMax-seg.vaddr {
				return out, false
			}
			prevEnd = seg.vaddr + seg.memsz
		}
	}
	if entry < out.segments[0].vaddr || entry >= out.segments[0].vaddr+out.segments[0].filesz {
		return out, false
	}
	return out, true
}

func measureStaticAdmissionELF(header admissionELFHeader, argc int) admissionELFImage {
	slots := make(map[uint64]bool)
	initialSlots := make(map[uint64]bool)
	var memoryPages, eagerPages uint64
	for i, seg := range header.segments[:header.count] {
		filePages := admissionAlignUpPages(seg.filesz)
		memPages := admissionAlignUpPages(seg.memsz)
		spanPages := memPages
		argvFirst := memPages
		if header.gap && i == header.count-1 && argc > 0 {
			blockOff := (seg.memsz + 7) &^ uint64(7)
			cover := admissionAlignUpPages(blockOff + admissionELFArgEnvBytes)
			argvFirst = blockOff / admissionELFPageBytes
			if cover > spanPages {
				spanPages = cover
			}
		}
		eager := spanPages
		runPage := uint64(0)
		if header.gap {
			runPage = max(argvFirst, filePages)
			eager = filePages
			if spanPages > runPage {
				eager += spanPages - runPage
			}
		}
		memoryPages += spanPages
		eagerPages += eager
		admissionTableSlotRange(slots, seg.vaddr, spanPages*admissionELFPageBytes)
		if header.gap {
			admissionTableSlotRange(initialSlots, seg.vaddr, filePages*admissionELFPageBytes)
			if spanPages > runPage {
				admissionTableSlotRange(initialSlots, seg.vaddr+runPage*admissionELFPageBytes, (spanPages-runPage)*admissionELFPageBytes)
			}
		} else {
			admissionTableSlotRange(initialSlots, seg.vaddr, spanPages*admissionELFPageBytes)
		}
	}
	return admissionELFImage{memoryPages: memoryPages, tableSlots: uint64(len(slots)),
		eagerPages: eagerPages, initialTableSlots: uint64(len(initialSlots))}
}

func measureDynamicAdmissionELF(header admissionELFHeader) admissionELFImage {
	head, ok := readAdmissionELFHead(header.interp)
	if !ok {
		return fallbackAdmissionELFImage()
	}
	interp, ok := parseAdmissionELF(head, false)
	if !ok {
		return fallbackAdmissionELFImage()
	}
	slots := make(map[uint64]bool)
	var memoryPages uint64
	pos := uint64(admissionELFTextBase)
	for _, seg := range header.segments[:header.count] {
		memoryPages += admissionAlignUpPages(seg.memsz)
		admissionTableSlotRange(slots, pos, seg.memsz)
		pos += seg.memsz
	}
	for _, seg := range interp.segments[:interp.count] {
		memoryPages += admissionAlignUpPages(seg.memsz)
		admissionTableSlotRange(slots, seg.vaddr, seg.memsz)
	}
	memoryPages += admissionELFLibPages
	admissionTableSlotRange(slots, admissionELFLibVA, admissionELFLibPages*admissionELFPageBytes)
	return admissionELFImage{memoryPages: memoryPages, tableSlots: uint64(len(slots)),
		eagerPages: memoryPages, initialTableSlots: uint64(len(slots))}
}

func fallbackAdmissionELFImage() admissionELFImage {
	const roundedImagePages = admissionELFMapMax/admissionELFPageBytes + admissionELFMaxSegments
	fallbackPages := uint64(2*roundedImagePages + admissionELFLibPages)
	fallbackSlots := uint64(admissionELFGapBaseMax / admissionELFTableBytes)
	return admissionELFImage{
		memoryPages:       fallbackPages,
		tableSlots:        fallbackSlots,
		eagerPages:        fallbackPages,
		initialTableSlots: fallbackSlots,
	}
}

func measureAdmissionELFImage(name string, argc int) admissionELFImage {
	head, ok := readAdmissionELFHead(name)
	if !ok {
		return fallbackAdmissionELFImage()
	}
	header, ok := parseAdmissionELF(head, true)
	if !ok {
		return fallbackAdmissionELFImage()
	}
	if header.hasInterp {
		return measureDynamicAdmissionELF(header)
	}
	return measureStaticAdmissionELF(header, argc)
}

func imageMeasuredGoCost(service svcmanifest.Service) admissionCost {
	image := measureAdmissionELFImage(service.Argv[0], len(service.Argv))
	cost := defaultGoCost()
	if service.Mem != nil {
		cost.memoryPages += image.eagerPages
		cost.tablePages += image.initialTableSlots
	} else {
		cost.memoryPages += image.memoryPages
		cost.tablePages += image.tableSlots
	}
	return cost
}
