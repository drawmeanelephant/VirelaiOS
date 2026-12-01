//go:build virelai

package main

import (
	"errors"
	"strconv"

	"virelai/vi"
)

// atomicWriteFile publishes through the guest file channel's crash-safe
// primitive: sacrificial sibling temp, fsync before close, delete+rename.
func atomicWriteFile(path string, b []byte) error {
	if rc := vi.WriteFileSafe(path, b); rc < 0 {
		return errors.New("WriteFileSafe rc=" + strconv.FormatInt(rc, 10))
	}
	return nil
}
