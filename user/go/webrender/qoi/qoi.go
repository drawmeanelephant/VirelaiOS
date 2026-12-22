// Package qoi decodes "Quite OK Image" rasters into 0xAARRGGBB words,
// row-major — the same layout webrender surfaces and the seat's scanout
// words use. It is the leaf factored out of virelai/webrender's DecodeImage
// (M-launcher, #2054) so a guest that paints one emblem — the Go seat's
// launcher — links a hundred-line decoder rather than the layout engine.
// The webrender package delegates to this; the decode itself is unchanged.
package qoi

import "errors"

// Magic is the four-byte tag a QOI stream opens with.
const Magic = "qoif"

// Decode reads one QOI stream. maxDim bounds either axis and maxPixels bounds
// w*h — the caller names its own budget, so a hostile or fat-fingered header
// is refused before the raster allocates. pix is one 0xAARRGGBB word per
// pixel, row-major.
func Decode(data []byte, maxDim, maxPixels int) (w, h int, pix []uint32, err error) {
	if len(data) < 14 {
		return 0, 0, nil, errors.New("qoi: header truncated")
	}
	if string(data[:4]) != Magic {
		return 0, 0, nil, errors.New("qoi: bad magic")
	}
	w = int(be32(data[4:8]))
	h = int(be32(data[8:12]))
	if w <= 0 || h <= 0 || w > maxDim || h > maxDim || w*h > maxPixels {
		return 0, 0, nil, errors.New("qoi: geometry rejected")
	}
	pix = make([]uint32, w*h)

	err = decodePixels(data, pix, false)
	// Older GoPaint and GoView saves omitted alpha from the index hash.
	// They have no version tag. Prefer standard QOI whenever possible,
	// retrying from the start only on an impossible index reference.
	if err == errIndex {
		err = decodePixels(data, pix, true)
	}
	if err != nil {
		return 0, 0, nil, err
	}
	return w, h, pix, nil
}

var errIndex = errors.New("qoi: unpopulated index slot")

func decodePixels(data []byte, pix []uint32, legacy bool) error {
	var index [64]uint32
	var px uint32 = 0xff000000
	p := 14
	n := len(pix)
	i := 0
	for i < n {
		if p >= len(data) {
			return errors.New("qoi: stream truncated")
		}
		b1 := data[p]
		p++
		switch {
		case b1 == 0xfe: // QOI_OP_RGB
			if p+3 > len(data) {
				return errors.New("qoi: rgb truncated")
			}
			px = px&0xff000000 | uint32(data[p])<<16 | uint32(data[p+1])<<8 | uint32(data[p+2])
			p += 3
		case b1 == 0xff: // QOI_OP_RGBA
			if p+4 > len(data) {
				return errors.New("qoi: rgba truncated")
			}
			// Spec order is R,G,B,A — the alpha byte is the LAST of the
			// four. (This read A,R,G,B until #2986's encoder promotion made
			// the asymmetry round-trip-visible; every opaque fixture hid it.)
			px = uint32(data[p+3])<<24 | uint32(data[p])<<16 | uint32(data[p+1])<<8 | uint32(data[p+2])
			p += 4
		case b1>>6 == 0: // QOI_OP_INDEX
			px = index[b1]
			// Zero-initialized transparent black hashes only to slot zero.
			if px == 0 && b1 != 0 {
				return errIndex
			}
		case b1>>6 == 1: // QOI_OP_DIFF
			dr := int((b1>>4)&3) - 2
			dg := int((b1>>2)&3) - 2
			db := int(b1&3) - 2
			px = delta(px, dr, dg, db)
		case b1>>6 == 2: // QOI_OP_LUMA
			if p >= len(data) {
				return errors.New("qoi: luma truncated")
			}
			b2 := data[p]
			p++
			vg := int(b1&0x3f) - 32
			px = delta(px, int(b2>>4)-8+vg, vg, int(b2&0x0f)-8+vg)
		default: // QOI_OP_RUN
			run := int(b1&0x3f) + 1
			// A run may span the end of the buffer only if the file is
			// malformed; clamp rather than write past the image.
			if i+run > n {
				run = n - i
			}
			for k := 0; k < run; k++ {
				pix[i] = px
				i++
			}
			if !legacy {
				index[Hash(px)] = px
			}
			continue
		}
		pix[i] = px
		if legacy {
			index[Hash(px&0xffffff)] = px
		} else {
			index[Hash(px)] = px
		}
		i++
	}
	return nil
}

// Hash selects one of the 64 QOI index slots using all four channels.
func Hash(px uint32) uint32 {
	return ((px>>16&0xff)*3 + (px>>8&0xff)*5 + (px&0xff)*7 + (px>>24)*11) & 63
}

func delta(px uint32, dr, dg, db int) uint32 {
	r := int(px>>16&0xff) + dr
	g := int(px>>8&0xff) + dg
	b := int(px&0xff) + db
	return px&0xff000000 | uint32(byte(r))<<16 | uint32(byte(g))<<8 | uint32(byte(b))
}

func be32(b []byte) uint32 {
	return uint32(b[0])<<24 | uint32(b[1])<<16 | uint32(b[2])<<8 | uint32(b[3])
}
