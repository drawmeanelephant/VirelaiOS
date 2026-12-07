//go:build virelai

package main

// zipRawSvc6 is the slot-79 gateway for contained ZIP filesystem operations.
// The linknamed rawsvc6 symbol lives in meta_guest.go; keeping this one-line
// wrapper build-tagged lets the host tests substitute an in-memory backend.
func zipRawSvc6(num uintptr, a0, a1, a2, a3, a4, a5 uintptr) int64 {
	return rawsvc6(num, a0, a1, a2, a3, a4, a5)
}
