package ical

import "virelai/clockfmt"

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

// StampEpoch resolves one stamp to an instant in its own zone.
func StampEpoch(st Stamp, local clockfmt.Zone) int64 {
	return clockfmt.Epoch(st.Wall, ZoneForStamp(st, local))
}

// Expand resolves ev's occurrences whose instants intersect [from,to).
// Expansion is generated in civil time, so a weekly 09:00 TZID event stays
// at 09:00 across DST; the zone conversion happens only after the civil
// recurrence instance is known. At most limit (bounded by
// MaxWindowOccurrences) occurrences are returned; truncated reports whether
// another in-window occurrence existed beyond that bound.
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
		} else {
			exAt[StampEpoch(x, local)] = true
		}
	}
	untilAt := int64(0)
	if ev.Rule.HasUntil && !ev.Rule.Until.Date {
		untilAt = StampEpoch(ev.Rule.Until, local)
	}
	afterUntil := func(wall, at int64) bool {
		if !ev.Rule.HasUntil {
			return false
		}
		if ev.Rule.Until.Date {
			return wall > ev.Rule.Until.Wall
		}
		return at > untilAt
	}

	generated := 0
	done := false
	consider := func(wall int64) {
		if done || wall < ev.Start.Wall {
			return
		}
		at := clockfmt.Epoch(wall, z)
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
