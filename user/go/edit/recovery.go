package main

import (
	"bytes"

	"virelai/appkit"
	"virelai/vi"
)

const (
	draftQuiet    = 750e6
	draftMaxDelay = 5e9
	draftRetry    = 2e9
)

var draftNow = vi.Nanos

type draftState struct {
	restored   bool
	generation uint64
	copyOf     string // conflict copy: keep checkpointing under the original identity
	due, limit int64
	failed     bool
}

func (s *draftState) changed(now int64) {
	if s.failed {
		return // typing must not push back the retry
	}
	if s.limit == 0 {
		s.limit = now + draftMaxDelay
	}
	s.due = min(now+draftQuiet, s.limit)
}

// Use the ring's existing lease when the source is open, including when
// updating a separate recovered copy. Otherwise hold it for this operation.
func (e *editor) withSource(path string, run func() error) error {
	var d *doc
	if i := e.docIndex(path); i < 0 {
		d = &doc{path: path}
		defer releaseLeaseOf(d)
	} else {
		d = e.liveDoc(i)
	}
	if ensureLeaseOf(d) < 0 {
		return errDraftUnavailable
	}
	return run()
}

func (d *doc) draftPath() string {
	if d.draft.copyOf != "" {
		return d.draft.copyOf
	}
	return d.path
}

func (e *editor) checkpointDue(now int64) bool {
	was := e.draftWarning
	e.draftWarning = false
	for i := range e.docList() {
		d := e.liveDoc(i)
		s := &d.draft
		if d.dirty && s.due != 0 && now >= s.due {
			path := d.draftPath()
			err := e.withSource(path, func() error {
				snapshot := *d
				snapshot.path = path
				g, err := checkpointDraft(&snapshot, s.generation)
				if err == nil {
					s.generation = g
					vi.ConsoleLine("goedit: checkpoint " + path)
				}
				return err
			})
			s.due, s.limit, s.failed = 0, 0, err != nil
			if s.failed {
				s.due = now + draftRetry
			}
		}
		e.draftWarning = e.draftWarning || s.failed
	}
	return was != e.draftWarning
}

func (e *editor) retireDraft() {
	if g := e.draft.generation; g != 0 {
		path := e.draftPath()
		if e.withSource(path, func() error { return removeDraft(path, g) }) != nil {
			e.raiseBanner("Draft retained: " + path)
		}
	}
	e.draft = draftState{}
}

func (e *editor) findDrafts() {
	store, _ := scanDrafts()
	for _, r := range store.slots {
		if r.path == "" {
			continue
		}
		if i := e.docIndex(r.path); i >= 0 {
			d := e.liveDoc(i)
			if d.dirty && d.diskLen == r.baseLen && d.diskHash == r.baseHash && bytes.Equal(d.buf, r.buf) {
				d.draft = draftState{generation: r.generation, restored: true}
				continue
			}
		}
		e.offers = append(e.offers, r)
	}
	e.offerNext()
}

func (e *editor) offerNext() {
	if e.banner.Open || len(e.offers) == 0 {
		return
	}
	e.offering = true
	path := e.offers[0].path
	e.raiseBanner("Draft: "+baseOf(path)+"  "+path,
		appkit.BannerAction{ID: "restore", Label: "Restore"},
		appkit.BannerAction{ID: "later", Label: "Later"},
		appkit.BannerAction{ID: "discard", Label: "Discard"})
}

func (e *editor) resolveDraft(choice string) {
	r := e.offers[0]
	e.offers, e.offering = e.offers[1:], false
	if choice != "restore" && choice != "discard" {
		return
	}
	err := e.withSource(r.path, func() error {
		if choice == "discard" {
			return removeDraft(r.path, r.generation)
		}
		// A prompt can outlive a different writer's save or checkpoint.
		store, _ := scanDrafts()
		for _, current := range store.slots {
			if current.path == r.path && current.generation == r.generation {
				return e.restoreDraft(current)
			}
		}
		return errDraftStale
	})
	if err != nil {
		e.raiseBanner("Draft deferred: " + err.Error())
	}
}

// ReadFileAll truncates at maxBuffer. A full read cannot prove equality.
func unchangedSource(path string, size int, hash uint64) ([]byte, bool) {
	base, rc := bufRead(path, maxBuffer)
	return base, rc >= 0 && len(base) < maxBuffer && len(base) == size && fnv1a64(base) == hash
}

func (e *editor) restoreDraft(r draftRecord) error {
	base, unchanged := unchangedSource(r.path, r.baseLen, r.baseHash)
	i := e.docIndex(r.path)
	copyNeeded := !unchanged || (i >= 0 && e.docs[i].dirty)
	d := doc{path: r.path, base: base, buf: r.buf, cur: len(r.buf), dirty: true,
		diskLen: r.baseLen, diskHash: r.baseHash, draft: draftState{generation: r.generation, restored: true}}
	if copyNeeded {
		d.path += ".recovered"
		d.draft.copyOf = r.path
		if e.docIndex(d.path) >= 0 {
			return errDraftFull
		}
		i = -1
	} else {
		// Replay the recovery as one undoable replacement. Later session
		// saves can then replay subsequent edits from the actual file.
		d.hist.push(editOp{kind: opEdit, sp: []splice{{old: base, ins: r.buf}}})
	}
	if i < 0 {
		if len(e.docs) >= bufMax {
			return errDraftFull
		}
		i = len(e.docs)
		e.docs = append(e.docs, doc{})
	}
	e.activateDoc(i)
	d.lease = e.lease
	e.doc = d
	e.syncDocs()
	vi.ConsoleLine("goedit: restored draft " + d.path)
	return nil
}
