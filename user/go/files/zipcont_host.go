//go:build !virelai

package main

import "virelai/vi"

// zipRawSvc6 has no kernel on host builds; production extraction therefore
// fails closed as target_invalid. Host tests replace zipFS with a fake whose
// semantics model the pinned operations.
func zipRawSvc6(num uintptr, a0, a1, a2, a3, a4, a5 uintptr) int64 {
	return -vi.ErrENOSYS
}
