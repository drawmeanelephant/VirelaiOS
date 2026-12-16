// Package onboarding records the invitation decision, not workspace progress.
package onboarding

import "virelai/vi"

// The session profile mounts its persistent share at /host.
const path = "/host/GOWELCOME.STATE"

type Outcome string

const (
	Dismissed         Outcome = "dismissed"
	SkippedAll        Outcome = "skipped-all"
	FinishedWithSkips Outcome = "partial"
	Completed         Outcome = "completed"
)

// Session retains the decision even when this profile cannot save it.
// Opening or restoring Welcome never clears the invitation decision.
type Session struct {
	outcome Outcome
}

var (
	read  = vi.ReadFileAll
	write = vi.WriteFileSafe
)

func Load() Session {
	b, rc := read(path, 32)
	if rc < 0 {
		return Session{}
	}
	o := Outcome(b)
	if !o.valid() {
		return Session{}
	}
	return Session{outcome: o}
}

func (o Outcome) valid() bool {
	switch o {
	case Dismissed, SkippedAll, FinishedWithSkips, Completed:
		return true
	}
	return false
}

func (s Session) Outcome() Outcome { return s.outcome }
func (s Session) Suppressed() bool { return s.outcome != "" }

// Remember reports whether the decision reached the profile share.
func (s *Session) Remember(o Outcome) bool {
	if !o.valid() {
		return false
	}
	s.outcome = o
	return write(path, []byte(o)) >= 0
}
