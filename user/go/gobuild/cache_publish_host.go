//go:build !virelai

package main

import "os"

// atomicWriteFile is the host-test implementation of the same contract
// vi.WriteFileSafe provides in the guest: complete temp bytes, fsync, then
// one rename publication. POSIX rename replaces atomically; the guest's
// file channel cannot, which is why the virelai implementation sequences
// delete+rename inside vi.WriteFileSafe instead.
func atomicWriteFile(path string, b []byte) error {
	tmp := path + "~"
	f, err := os.OpenFile(tmp, os.O_WRONLY|os.O_CREATE|os.O_TRUNC, 0o644)
	if err != nil {
		return err
	}
	_, werr := f.Write(b)
	serr := f.Sync()
	cerr := f.Close()
	if werr != nil {
		_ = os.Remove(tmp)
		return werr
	}
	if serr != nil {
		_ = os.Remove(tmp)
		return serr
	}
	if cerr != nil {
		_ = os.Remove(tmp)
		return cerr
	}
	if err := os.Rename(tmp, path); err != nil {
		_ = os.Remove(tmp)
		return err
	}
	return nil
}
