package main

import "virelai/vi"

// ttyInput is the session's ordered input backlog. The tty is read in
// chunks while overlays decode one key at a time, so the bytes after a
// row-firing key already belong to whatever runs next — dropping them
// makes fast typing (and the gate's paced chord bursts) lose keys.
type ttyInput struct {
	pending []byte
}

// read returns the oldest pending bytes before touching the fd, preserving
// the original byte order across overlay handoffs.
func (in *ttyInput) read(fd uint32, buf []byte) (int, int64) {
	if len(in.pending) > 0 {
		n := copy(buf, in.pending)
		copy(in.pending, in.pending[n:])
		in.pending = in.pending[:len(in.pending)-n]
		return n, 0
	}
	return vi.FileRead(fd, buf)
}

// unreadFront puts bytes already read but not decoded back ahead of the
// backlog. They are older than anything still pending or unread on the fd.
func (in *ttyInput) unreadFront(b []byte) {
	if len(b) == 0 {
		return
	}
	nb := make([]byte, 0, len(b)+len(in.pending))
	nb = append(nb, b...)
	nb = append(nb, in.pending...)
	in.pending = nb
}
