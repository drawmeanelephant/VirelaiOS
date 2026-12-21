package qoi

import (
	"slices"
	"testing"
)

// Hand-authored bytes keep the encoder and decoder from concealing a shared bug.
func TestDecodePixels(t *testing.T) {
	for _, tc := range []struct {
		name string
		ops  []byte
		want []uint32
	}{
		{
			// (255*3 + 129*11) mod 64 = 8. RGB inherits alpha 129.
			"alpha index and run",
			[]byte{0xff, 255, 0, 0, 129, 0xfe, 0, 0, 255, 8, 0xc1},
			[]uint32{0x81ff0000, 0x810000ff, 0x81ff0000, 0x81ff0000, 0x81ff0000},
		},
		{
			// DIFF (-1,1,0), LUMA (1,-1,-2) both cross byte boundaries.
			"channel wrap",
			[]byte{0x5e, 0x9f, 0xa7},
			[]uint32{0xffff0100, 0xff0000fe},
		},
		{
			// Legacy black occupies slot 0. Red's legacy slot 61 forces
			// a full replay, including the earlier, ambiguous reference.
			"legacy replay",
			[]byte{0xfe, 0, 0, 255, 0xfe, 0, 0, 0, 0xfe, 255, 0, 0, 0, 61},
			[]uint32{0xff0000ff, 0xff000000, 0xffff0000, 0xff000000, 0xffff0000},
		},
		{
			// Without an impossible slot there is no dialect marker.
			// Standard transparent black wins over legacy opaque black.
			"ambiguous slot zero",
			[]byte{0xfe, 255, 0, 0, 0xfe, 0, 0, 0, 0},
			[]uint32{0xffff0000, 0xff000000, 0},
		},
	} {
		t.Run(tc.name, func(t *testing.T) {
			data := append([]byte("qoif"), 0, 0, 0, byte(len(tc.want)), 0, 0, 0, 1, 4, 0)
			data = append(data, tc.ops...)
			data = append(data, 0, 0, 0, 0, 0, 0, 0, 1)
			_, _, got, err := Decode(data, 64, 64)
			if err != nil || !slices.Equal(got, tc.want) {
				t.Fatalf("got %08x, %v; want %08x", got, err, tc.want)
			}
		})
	}
}
