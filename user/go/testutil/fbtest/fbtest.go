// Package fbtest is the host-side framebuffer the golden-image tests share:
// one 0xAARRGGBB word per pixel, the word layout the guest window's
// B8G8R8X8 back-buffer has. It was extracted from the byte-identical copies
// webrender and ttf each carried in their golden tests.
package fbtest

import (
	"bytes"
	"image"
	"image/png"
	"testing"
)

// FB is a host-side 32-bpp surface storing pixels exactly as the guest
// fills them.
type FB struct {
	W, H int
	Px   []uint32
}

// New returns a w by h surface filled with bg.
func New(w, h int, bg uint32) *FB {
	f := &FB{W: w, H: h, Px: make([]uint32, w*h)}
	for i := range f.Px {
		f.Px[i] = bg
	}
	return f
}

// At returns the pixel at (x, y), or 0 when out of bounds.
func (f *FB) At(x, y int) uint32 {
	if x < 0 || y < 0 || x >= f.W || y >= f.H {
		return 0
	}
	return f.Px[y*f.W+x]
}

// Count returns how many pixels satisfy pred.
func (f *FB) Count(pred func(uint32) bool) int {
	n := 0
	for _, v := range f.Px {
		if pred(v) {
			n++
		}
	}
	return n
}

// PNGBytes encodes the surface as an opaque RGBA PNG.
func (f *FB) PNGBytes(t *testing.T) []byte {
	t.Helper()
	img := image.NewRGBA(image.Rect(0, 0, f.W, f.H))
	for i, v := range f.Px {
		img.Pix[4*i+0] = byte(v >> 16)
		img.Pix[4*i+1] = byte(v >> 8)
		img.Pix[4*i+2] = byte(v)
		img.Pix[4*i+3] = 0xFF
	}
	var buf bytes.Buffer
	if err := png.Encode(&buf, img); err != nil {
		t.Fatalf("png: %v", err)
	}
	return buf.Bytes()
}
