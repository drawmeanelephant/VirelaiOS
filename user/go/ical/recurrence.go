package ical

import (
	"sort"

	"virelai/clockfmt"
)

// Occurrence is one recurrence instance after zone resolution. At is the
// Unix instant used for scheduling; Wall is the civil recurrence reading
// that produced it.
type Occurrence struct {
	At   int64
	Wall int64
}

// ZoneForStamp chooses the resolver a stamp means: UTC for Z, its TZID for
// an anchored stamp, and local for floating or all-day values.
func ZoneForStamp(st Stamp, local clockfmt.Zone) clockfmt.Zone {
	if st.UTC {
		return clockfmt.UTC
	}
	if st.TZID != "" {
		if z, ok := clockfmt.Parse(st.TZID); ok {
			return z
		}
	}
	return local
}

// StampEpoch resolves one stamp to an instant in its own zone using
// clockfmt's total scheduling fallback. It is for cursor/search bounds only;
// calendar value identity and recurrence matching use ResolveStamp so a
// nonexistent wall time never aliases a real transition instant.
func StampEpoch(st Stamp, local clockfmt.Zone) int64 {
	return clockfmt.Epoch(st.Wall, ZoneForStamp(st, local))
}

// ResolveStamp resolves one stamp as an RFC 5545 calendar value and reports
// whether its wall reading exists in that stamp's zone. Ambiguous repeated
// wall times use their first instant. A nonexistent wall time is interpreted
// with the UTC offset in force before the gap (§3.3.5 and verified erratum
// 4271), so it denotes the shifted instant — it is neither erased nor pinned
// to the transition instant the alarm scheduling fallback uses.
func ResolveStamp(st Stamp, local clockfmt.Zone) (int64, clockfmt.WallResolution) {
	z := ZoneForStamp(st, local)
	return resolveCalendarEpoch(st.Wall, z)
}

// resolveCalendarEpoch adapts clockfmt's wall classification to RFC 5545's
// explicit DATE-TIME meaning. clockfmt.ResolveEpoch deliberately returns the
// transition instant as a total scheduling fallback for a nonexistent wall;
// at-1 is therefore inside the pre-transition state, whose offset is the one
// RFC 5545 requires for interpreting the wall value.
func resolveCalendarEpoch(wall int64, z clockfmt.Zone) (int64, clockfmt.WallResolution) {
	at, resolution := clockfmt.ResolveEpoch(wall, z)
	if resolution == clockfmt.WallNonexistent {
		before := clockfmt.Offset(at-1, z)
		at = wall - before
	}
	return at, resolution
}

// exDateKey is the temporal identity of one exception in the decoder's
// value domain. Timed exceptions compare by the RFC 5545 instant expansion
// will use; all-day exceptions compare by civil date.
type exDateKey struct {
	date bool
	at   int64
}

func keyForExDate(st Stamp, local clockfmt.Zone) exDateKey {
	if st.Date {
		return exDateKey{date: true, at: st.Wall}
	}
	at, _ := ResolveStamp(st, local)
	return exDateKey{at: at}
}

func exDateKeyLess(a, b exDateKey) bool {
	if a.date != b.date {
		return a.date
	}
	return a.at < b.at
}

// exDateRepRank chooses a stable spelling inside one duplicate instant
// group. UTC is the canonical anchor; otherwise the lexically smaller TZID
// wins, then the wall reading. The choice is representation only — every
// spelling in the group has already been proven to be the same instant.
func exDateRepRank(st Stamp) int {
	if st.UTC {
		return 0
	}
	if st.TZID != "" {
		return 1
	}
	return 2
}

func exDateRepLess(a, b Stamp) bool {
	ra, rb := exDateRepRank(a), exDateRepRank(b)
	if ra != rb {
		return ra < rb
	}
	if a.TZID != b.TZID {
		return a.TZID < b.TZID
	}
	return a.Wall < b.Wall
}

// canonicalizeExDates sorts the exception set by temporal identity and
// removes duplicate instants. Distinct civil readings in distinct zones
// survive because their instants differ; aliases of one instant collapse to
// one deterministic representative. This is normalization of the set RFC
// 5545 defines, not a rewrite of distinct input values.
func canonicalizeExDates(xs []Stamp, local clockfmt.Zone) []Stamp {
	if len(xs) < 2 {
		return xs
	}
	type entry struct {
		key exDateKey
		st  Stamp
	}
	entries := make([]entry, len(xs))
	for i, x := range xs {
		entries[i] = entry{key: keyForExDate(x, local), st: x}
	}
	sort.Slice(entries, func(i, j int) bool {
		a, b := entries[i], entries[j]
		if exDateKeyLess(a.key, b.key) {
			return true
		}
		if exDateKeyLess(b.key, a.key) {
			return false
		}
		return exDateRepLess(a.st, b.st)
	})
	out := make([]Stamp, 0, len(entries))
	var last exDateKey
	haveLast := false
	for _, ent := range entries {
		if haveLast && ent.key == last {
			continue
		}
		out = append(out, ent.st)
		last, haveLast = ent.key, true
	}
	return out
}

// CanonicalExDates renders the exception set in one canonical temporal
// domain for equality: every timed value becomes its UTC instant after the
// same RFC 5545 zone resolution expansion uses, including the pre-gap
// interpretation of a nonexistent wall. The set is sorted and deduped.
// All-day values remain civil dates. The stored/exported event keeps its
// original spellings; this canonical form is for identity comparisons.
func CanonicalExDates(xs []Stamp, local clockfmt.Zone) []Stamp {
	if len(xs) == 0 {
		return nil
	}
	out := make([]Stamp, len(xs))
	for i, x := range xs {
		if x.Date {
			out[i] = x
		} else {
			at, _ := ResolveStamp(x, local)
			out[i] = Stamp{Wall: at, UTC: true}
		}
	}
	sort.Slice(out, func(i, j int) bool {
		a, b := out[i], out[j]
		if a.Date != b.Date {
			return a.Date
		}
		if a.Wall != b.Wall {
			return a.Wall < b.Wall
		}
		if a.UTC != b.UTC {
			return a.UTC
		}
		return a.TZID < b.TZID
	})
	n := 0
	for _, x := range out {
		if n != 0 && out[n-1] == x {
			continue
		}
		out[n] = x
		n++
	}
	return out[:n]
}

// Expand resolves ev's occurrences whose instants intersect [from,to).
// Expansion is generated in civil time, so a weekly 09:00 TZID event stays
// at 09:00 across DST; the zone conversion happens only after the civil
// recurrence instance is known. A spring-gap civil reading is interpreted
// with the pre-gap UTC offset exactly as RFC 5545 §3.3.5 defines an explicit
// DATE-TIME; verified erratum 4271 makes the same rule apply to recurrence
// instances, so it both occurs and consumes COUNT. A repeated autumn reading
// is one occurrence at its earliest instant, and EXDATE matching uses that
// same instant. At most limit
// (bounded by MaxWindowOccurrences) occurrences are returned; truncated
// reports whether another in-window occurrence existed beyond that bound.
func Expand(ev Event, from, to int64, local clockfmt.Zone, limit int) (out []Occurrence, truncated bool) {
	if limit <= 0 || limit > MaxWindowOccurrences {
		limit = MaxWindowOccurrences
	}
	if from >= to || !ev.HasStart || validateEvent(&ev) != "" {
		return nil, false
	}
	z := ZoneForStamp(ev.Start, local)

	exWall := map[int64]bool{}
	exAt := map[int64]bool{}
	for _, x := range ev.ExDates {
		if x.Date {
			exWall[x.Wall] = true
			continue
		}
		at, _ := ResolveStamp(x, local)
		exAt[at] = true
	}
	startFloating := !ev.Start.UTC && ev.Start.TZID == ""
	afterUntil := func(wall, at int64) bool {
		if !ev.Rule.HasUntil {
			return false
		}
		if ev.Rule.Until.Date || startFloating {
			return wall > ev.Rule.Until.Wall
		}
		return at > ev.Rule.Until.Wall
	}

	generated := 0
	done := false
	consider := func(wall int64) {
		if done || wall < ev.Start.Wall {
			return
		}
		at := clockfmt.Epoch(wall, z)
		if !ev.Start.Date {
			at, _ = resolveCalendarEpoch(wall, z)
		}
		if afterUntil(wall, at) {
			done = true
			return
		}
		generated++
		excluded := exWall[wall]
		if !ev.Start.Date {
			excluded = exAt[at]
		}
		if !excluded && at >= from && at < to {
			out = append(out, Occurrence{At: at, Wall: wall})
			if len(out) > limit {
				out = out[:limit]
				truncated = true
				done = true
			}
		}
		if ev.Rule.Count > 0 && generated >= ev.Rule.Count {
			done = true
		}
	}

	if ev.Rule.Freq == FreqNone {
		consider(ev.Start.Wall)
		return out, truncated
	}

	// Three days of wall margin covers every curated zone offset and a
	// monthly candidate near a period boundary; filtering remains by epoch.
	loWall := from - 3*86400
	hiWall := to + 3*86400
	tod := ev.Start.Wall % 86400
	startDay := floorDiv(ev.Start.Wall, 86400)
	loDay := floorDiv(loWall, 86400)
	scanned := 0
	const maxRuleScan = 4096

	switch ev.Rule.Freq {
	case FreqDaily:
		day := startDay
		if ev.Rule.Count == 0 && loDay > day {
			day = loDay
		}
		for !done && day*86400 <= hiWall && scanned < maxRuleScan {
			scanned++
			consider(day*86400 + tod)
			day++
		}
	case FreqWeekly:
		week := startDay - int64(weekdayOfDays(startDay))
		loWeek := loDay - int64(weekdayOfDays(loDay))
		if ev.Rule.Count == 0 && loWeek > week {
			week = loWeek
		}
		mask := ev.Rule.WeekdayMask
		if mask == 0 {
			mask = 1 << weekdayOfDays(startDay)
		}
		for !done && week*86400 <= hiWall && scanned < maxRuleScan {
			scanned++
			for w := 0; w < 7 && !done; w++ {
				if mask&(1<<w) == 0 {
					continue
				}
				consider((week+int64(w))*86400 + tod)
			}
			week += 7
		}
	case FreqMonthly:
		sy, sm, sd := civilFromDays(startDay)
		y, m := sy, sm
		if ev.Rule.Count == 0 {
			ly, lm, _ := civilFromDays(loDay)
			if monthIndex(ly, lm) > monthIndex(y, m) {
				y, m = ly, lm
			}
		}
		for !done && scanned < maxRuleScan {
			first := daysFromCivil(y, m, 1)
			if first*86400 > hiWall {
				break
			}
			scanned++
			dim := daysInMonth(y, m)
			for d := 1; d <= dim && !done; d++ {
				if !monthlySelected(ev.Rule, y, m, d, dim, sd) {
					continue
				}
				consider((first+int64(d-1))*86400 + tod)
			}
			m++
			if m > 12 {
				m = 1
				y++
			}
		}
	}
	if scanned >= maxRuleScan && !done {
		truncated = true
	}
	return out, truncated
}

func monthIndex(y, m int) int { return y*12 + m - 1 }

func weekdayOfDays(days int64) int {
	r := int((days + 4) % 7) // day zero (1970-01-01) was Thursday.
	if r < 0 {
		r += 7
	}
	return r
}

// monthlySelected applies the monthly BYDAY/BYMONTHDAY mask for one real
// day. With neither modifier the monthly default is DTSTART's day of month.
func monthlySelected(r Rule, y, m, d, dim, startDay int) bool {
	if r.MonthDayMask != 0 {
		neg := d - dim - 1 // last day is -1.
		return r.MonthDayMask&(monthDayBit(d)|monthDayBit(neg)) != 0
	}
	if r.WeekdayMask != 0 {
		w := weekdayOfDays(daysFromCivil(y, m, d))
		if r.WeekdayMask&(1<<w) == 0 {
			return false
		}
		ord := int(r.WeekdayOrd[w])
		switch {
		case ord == 0:
			return true
		case ord > 0:
			return (d-1)/7+1 == ord
		default:
			return (dim-d)/7+1 == -ord
		}
	}
	return d == startDay
}

// ruleSynchronized enforces the bounded decoder's one RFC ambiguity away:
// DTSTART must itself match the rule, so COUNT's first instance and the
// generated recurrence set are unambiguous.
func ruleSynchronized(ev *Event) bool {
	day := floorDiv(ev.Start.Wall, 86400)
	switch ev.Rule.Freq {
	case FreqDaily:
		return true
	case FreqWeekly:
		mask := ev.Rule.WeekdayMask
		if mask == 0 {
			return true
		}
		return mask&(1<<weekdayOfDays(day)) != 0
	case FreqMonthly:
		y, m, d := civilFromDays(day)
		if ev.Rule.MonthDayMask == 0 && ev.Rule.WeekdayMask == 0 {
			return true
		}
		return monthlySelected(ev.Rule, y, m, d, daysInMonth(y, m), d)
	}
	return false
}
