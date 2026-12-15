package main

// draft.go — M227b (issue #4119): local compose drafts. A draft is one
// bounded file in the MAIL/ store, published through the same WriteFileSafe
// seam as the cache, so a crash can leave the slot absent or old but never
// half-written. The fixed slots are the count bound; the codec's byte ceiling
// is the size bound. Capacity, corrupt slots, oversize records and publish
// failures are named refusals — never silent loss of the in-memory compose
// pane.

import (
	"errors"
	"sort"
	"strconv"
	"strings"
)

const (
	draftCountMax = 4
	draftBytesMax = 80 * 1024
	draftExtraMax = 1024
	draftMagic    = "GOMAIL-DRAFT v2\n"
)

// draftRecord is the durable half of composeModel. at is the persistent
// creation ordinal (not a clock): DRAFTSEQ mints it across reboots. quote is
// the read-only reply/forward text the pane renders after the editable body;
// extra carries the validated threading header lines.
type draftRecord struct {
	at      int64
	to      string
	subject string
	body    string
	quote   string
	attach  string
	extra   []string
}

func draftSlotName(slot int) string { return "DRAFT-" + itoa(int64(slot)) }
func draftSlotPath(slot int) string { return cachePath(draftSlotName(slot)) }

func draftRefuse(why string) error { return mailError{"gomail: refuse draft " + why} }

func encodeDraft(d draftRecord) []byte {
	extra := strings.Join(d.extra, "\n")
	var b strings.Builder
	b.WriteString(draftMagic)
	nums := []int64{
		d.at,
		int64(len(d.to)), int64(len(d.subject)), int64(len(d.body)),
		int64(len(d.quote)), int64(len(d.attach)), int64(len(extra)),
	}
	for i, n := range nums {
		if i != 0 {
			b.WriteByte(' ')
		}
		b.WriteString(itoa(n))
	}
	b.WriteByte('\n')
	b.WriteString(d.to)
	b.WriteString(d.subject)
	b.WriteString(d.body)
	b.WriteString(d.quote)
	b.WriteString(d.attach)
	b.WriteString(extra)
	return []byte(b.String())
}

func draftDecimal(s string) (int64, bool) {
	if s == "" {
		return 0, false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
	}
	n, err := strconv.ParseInt(s, 10, 64)
	return n, err == nil
}

func draftUints(line string, want int) ([]int64, bool) {
	parts := strings.Split(line, " ")
	if len(parts) != want {
		return nil, false
	}
	out := make([]int64, want)
	for i, p := range parts {
		n, ok := draftDecimal(p)
		if !ok {
			return nil, false
		}
		out[i] = n
	}
	return out, true
}

// decodeDraft is encodeDraft's strict inverse. Every length must fit both
// the file and the pane/draft bounds, and the payload must end exactly where
// the header says; trailing bytes make the whole slot corrupt.
func decodeDraft(b []byte) (draftRecord, bool) {
	var d draftRecord
	if len(b) == 0 || len(b) > draftBytesMax || !strings.HasPrefix(string(b), draftMagic) {
		return d, false
	}
	rest := string(b[len(draftMagic):])
	end := strings.IndexByte(rest, '\n')
	if end < 0 {
		return d, false
	}
	nums, ok := draftUints(rest[:end], 7)
	if !ok || nums[0] < 0 {
		return d, false
	}
	payload := rest[end+1:]
	total := int64(0)
	for _, n := range nums[1:] {
		total += n
	}
	if total != int64(len(payload)) {
		return d, false
	}
	at := nums[0]
	lens := nums[1:]
	cut := func(i int) (string, bool) {
		n := lens[i]
		if n < 0 || n > int64(len(payload)) {
			return "", false
		}
		s := payload[:n]
		payload = payload[n:]
		return s, true
	}
	var okk bool
	if d.to, okk = cut(0); !okk || len(d.to) > compFieldMax {
		return draftRecord{}, false
	}
	if d.subject, okk = cut(1); !okk || len(d.subject) > compFieldMax {
		return draftRecord{}, false
	}
	if d.body, okk = cut(2); !okk || len(d.body) > compBodyMax {
		return draftRecord{}, false
	}
	if d.quote, okk = cut(3); !okk || len(d.quote) > bodyByteMax {
		return draftRecord{}, false
	}
	if d.attach, okk = cut(4); !okk || len(d.attach) > compAttachMax {
		return draftRecord{}, false
	}
	extra, okk := cut(5)
	if !okk || len(extra) > draftExtraMax || len(payload) != 0 {
		return draftRecord{}, false
	}
	d.at = at
	if extra != "" {
		d.extra = strings.Split(extra, "\n")
		if len(d.extra) > 4 {
			return draftRecord{}, false
		}
		for _, h := range d.extra {
			if !extraHeaderSafe(h) {
				return draftRecord{}, false
			}
		}
	}
	return d, true
}

func draftFromCompose(c composeModel) draftRecord {
	return draftRecord{
		at: c.draftSeq, to: string(c.to), subject: string(c.subject),
		body: string(c.body), quote: string(c.quote), attach: string(c.attach),
		extra: append([]string(nil), c.extraHeaders...),
	}
}

func composeFromDraft(d draftRecord, slot int) composeModel {
	return composeModel{
		live: true, draftSlot: slot, draftSeq: d.at,
		to: []byte(d.to), subject: []byte(d.subject), body: []byte(d.body),
		quote: []byte(d.quote), attach: []byte(d.attach),
		extraHeaders: append([]string(nil), d.extra...),
	}
}

type draftSlotState struct {
	slot   int
	rec    draftRecord
	exists bool
	valid  bool
}

// scanDraftSlots reads the fixed slots. Any present-but-unreadable or
// unparsable slot stays occupied: capacity never clobbers bytes it cannot
// honestly decode.
func scanDraftSlots() ([]draftSlotState, int) {
	out := make([]draftSlotState, 0, draftCountMax)
	occupied := 0
	for slot := 1; slot <= draftCountMax; slot++ {
		st := draftSlotState{slot: slot}
		b, err := cacheH.ReadShare(draftSlotPath(slot), draftBytesMax)
		if err == nil {
			st.exists = true
			occupied++
			st.rec, st.valid = decodeDraft(b)
		} else if !errors.Is(err, errCacheAbsent) {
			st.exists = true
			occupied++
		}
		out = append(out, st)
	}
	return out, occupied
}

func savedDrafts() []draftSlotState {
	slots, _ := scanDraftSlots()
	valid := slots[:0]
	for _, st := range slots {
		if st.valid {
			valid = append(valid, st)
		}
	}
	sort.Slice(valid, func(i, j int) bool {
		if valid[i].rec.at == valid[j].rec.at {
			return valid[i].slot > valid[j].slot
		}
		return valid[i].rec.at > valid[j].rec.at
	})
	return valid
}

func latestDraft() (draftSlotState, bool) {
	drafts := savedDrafts()
	if len(drafts) == 0 {
		return draftSlotState{}, false
	}
	return drafts[0], true
}

func reportDraftCorrupt() {
	slots, _ := scanDraftSlots()
	for _, st := range slots {
		if st.exists && !st.valid {
			say("gomail: refuse draft corrupt " + draftSlotName(st.slot))
		}
	}
}

func allocDraftSlot() (int, error) {
	slots, occupied := scanDraftSlots()
	if occupied >= draftCountMax {
		return 0, draftRefuse("full")
	}
	for _, st := range slots {
		if !st.exists {
			return st.slot, nil
		}
	}
	return 0, draftRefuse("full")
}

func draftSequencePath() string { return cachePath("DRAFTSEQ") }

// nextDraftSeq mints the persistent creation ordinal. The counter is part of
// the durable MAIL/ store, so ordering does not depend on a boot-monotonic
// clock; a corrupt counter refuses rather than silently restarting ordering.
func nextDraftSeq() (int64, error) {
	var cur int64
	b, err := cacheH.ReadShare(draftSequencePath(), 64)
	if err == nil {
		s := strings.TrimSuffix(string(b), "\n")
		n, ok := draftDecimal(s)
		if !ok || n < 0 || string(b) != s+"\n" {
			return 0, draftRefuse("sequence")
		}
		cur = n
	} else if !errors.Is(err, errCacheAbsent) {
		return 0, draftRefuse("sequence")
	}
	if cur == int64(^uint64(0)>>1) {
		return 0, draftRefuse("sequence")
	}
	next := cur + 1
	if err := cacheH.MkdirShare(cacheH.CacheDir()); err != nil {
		return 0, draftRefuse("sequence")
	}
	if err := cacheH.WriteShare(draftSequencePath(), []byte(itoa(next)+"\n")); err != nil {
		return 0, draftRefuse("sequence")
	}
	return next, nil
}

// allocDraft reserves a free slot and mints the ordinal the slot's records
// will carry for their lifetime.
func allocDraft() (int, int64, error) {
	slot, err := allocDraftSlot()
	if err != nil {
		return 0, 0, err
	}
	seq, err := nextDraftSeq()
	if err != nil {
		return 0, 0, err
	}
	return slot, seq, nil
}

func saveDraft(c composeModel) error {
	if c.draftSlot <= 0 || c.draftSlot > draftCountMax {
		return draftRefuse("slot")
	}
	b := encodeDraft(draftFromCompose(c))
	if len(b) > draftBytesMax {
		return draftRefuse("too-large")
	}
	if err := cacheH.MkdirShare(cacheH.CacheDir()); err != nil {
		return draftRefuse("publish")
	}
	if err := cacheH.WriteShare(draftSlotPath(c.draftSlot), b); err != nil {
		return draftRefuse("publish")
	}
	say("gomail: draft save " + draftSlotName(c.draftSlot))
	return nil
}

func deleteDraft(slot int) error {
	if slot <= 0 || slot > draftCountMax {
		return nil
	}
	if err := cacheH.DeleteShare(draftSlotPath(slot)); err != nil {
		return draftRefuse("delete")
	}
	say("gomail: draft drop " + draftSlotName(slot))
	return nil
}
