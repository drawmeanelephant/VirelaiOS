package ical

// ical_test.go — host pins for the M227c (#4120) v2 calendar bound:
// honoured all-day/TZID/recurring shapes decode exactly, unsupported shapes
// name their refusal, emission round-trips the model, and expansion stays
// bounded while preserving civil time across DST.

import (
	"reflect"
	"strings"
	"testing"

	"virelai/clockfmt"
)

func cal(body string) string {
	return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//t//EN\r\n" +
		body + "END:VCALENDAR\r\n"
}

func evt(body string) string {
	return "BEGIN:VEVENT\r\n" + body + "END:VEVENT\r\n"
}

func TestParseTimedZEvent(t *testing.T) {
	r, ok := Parse([]byte(cal(evt(
		"UID:a@b\r\nDTSTAMP:20261022T120000Z\r\n" +
			"DTSTART:20270615T143000Z\r\n" +
			"DTEND:20270615T153000Z\r\n" +
			"SUMMARY:Quarterly sync\r\n"))))
	if !ok || r.Total != 1 || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	ev := r.Events[0]
	if ev.Summary != "Quarterly sync" || !ev.Start.UTC || !ev.HasEnd || !ev.HasStart {
		t.Fatalf("event=%+v", ev)
	}
	want := int64(1813069800)
	if ev.Start.Wall != want || ev.End.Wall != want+3600 {
		t.Fatalf("start/end wall=%d/%d want %d/%d", ev.Start.Wall, ev.End.Wall, want, want+3600)
	}
}

func TestParseAllDay(t *testing.T) {
	for _, prop := range []string{"DTSTART;VALUE=DATE:20270617", "DTSTART:20270617"} {
		r, ok := Parse([]byte(cal(evt(prop + "\r\nSUMMARY:Conference\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Fatalf("%s r=%+v ok=%v", prop, r, ok)
		}
		ev := r.Events[0]
		if !ev.Start.Date || ev.Start.Wall != int64(1813190400) {
			t.Fatalf("%s event=%+v", prop, ev)
		}
	}
}

func TestParseTZIDWeekly(t *testing.T) {
	r, ok := Parse([]byte(cal(evt(
		"DTSTART;TZID=America/New_York:20270301T090000\r\n" +
			"SUMMARY:Weekly sync\r\n" +
			"RRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=6\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	ev := r.Events[0]
	if ev.Start.TZID != "America/New_York" || ev.Rule.Freq != FreqWeekly ||
		ev.Rule.WeekdayMask != 1<<1 || ev.Rule.Count != 6 {
		t.Fatalf("event=%+v", ev)
	}
}

func TestParseMonthlyAndExDates(t *testing.T) {
	r, ok := Parse([]byte(cal(evt(
		"DTSTART;TZID=Europe/Berlin:20270131T083000\r\n" +
			"RRULE:FREQ=MONTHLY;BYMONTHDAY=31,-1;UNTIL=20270630T063000Z\r\n" +
			"EXDATE;TZID=Europe/Berlin:20270228T083000,20270331T083000\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	ev := r.Events[0]
	if ev.Rule.Freq != FreqMonthly || !ev.Rule.HasUntil || len(ev.ExDates) != 2 ||
		ev.Rule.MonthDayMask&(monthDayBit(31)|monthDayBit(-1)) == 0 {
		t.Fatalf("event=%+v", ev)
	}
}

func TestParseOrdinalMonthlyByDay(t *testing.T) {
	r, ok := Parse([]byte(cal(evt(
		"DTSTART:20270105T120000\r\nRRULE:FREQ=MONTHLY;BYDAY=1TU;COUNT=3\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	ev := r.Events[0]
	if ev.Rule.WeekdayMask != 1<<2 || ev.Rule.WeekdayOrd[2] != 1 {
		t.Fatalf("rule=%+v", ev.Rule)
	}
}

func TestRefusalsAreNamed(t *testing.T) {
	cases := []struct{ name, body, why string }{
		{"bad-tzid", "DTSTART;TZID=Mars/Olympus:20270617T090000\r\n", "dtstart-tzid"},
		{"fixed-tzid", "DTSTART;TZID=UTC+05:30:20270617T090000\r\n", "dtstart-tzid"},
		{"yearly", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=YEARLY\r\n", "rrule"},
		{"interval", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=WEEKLY;INTERVAL=2\r\n", "rrule"},
		{"bysetpos", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=MONTHLY;BYDAY=MO;BYSETPOS=1\r\n", "rrule"},
		{"rdate", "DTSTART:20270618T100000Z\r\nRDATE:20270619T100000Z\r\n", "rdate"},
		{"recurrence-id", "DTSTART:20270618T100000Z\r\nRECURRENCE-ID:20270618T100000Z\r\n", "recurrence-id"},
		{"exrule", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=DAILY\r\nEXRULE:FREQ=WEEKLY\r\n", "exrule"},
		{"status-cancelled", "DTSTART:20270618T100000Z\r\nSTATUS:CANCELLED\r\n", "status"},
		{"duration", "DTSTART:20270618T100000Z\r\nDURATION:PT1H\r\n", "duration"},
		{"unknown-property", "DTSTART:20270618T100000Z\r\nX-EXPERIMENTAL-RRULE:whatever\r\n", "property"},
		{"bad-exdate", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=DAILY\r\nEXDATE:not-a-date\r\n", "exdate"},
		{"unsynced", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=WEEKLY;BYDAY=MO\r\n", "rrule"},
		{"bad-stamp", "DTSTART:tomorrow\r\n", "dtstart"},
		{"no-dtstart", "SUMMARY:orphan\r\n", "dtstart"},
		{"bad-hhmm", "DTSTART:20270618T100000Z\r\nX-VIRELAI-HHMM:960\r\n", "x-virelai"},
	}
	for _, c := range cases {
		r, ok := Parse([]byte(cal(evt(c.body))))
		if !ok || r.Total != 1 || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != c.why {
			t.Fatalf("%s: events=%d refusals=%+v want why=%s", c.name, len(r.Events), r.Refusals, c.why)
		}
	}
}

func TestNonCancellingStatusAccepted(t *testing.T) {
	for _, meta := range []string{"STATUS:CONFIRMED", "status:tentative"} {
		r, ok := Parse([]byte(cal(evt(
			"DTSTART:20270618T100000Z\r\nSUMMARY:Metadata\r\n" + meta + "\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Fatalf("%s: events=%d refusals=%+v", meta, len(r.Events), r.Refusals)
		}
	}
}

func TestNonOccurrenceMetadataAccepted(t *testing.T) {
	for _, meta := range []string{
		"ATTACH:https://example.com/agenda.pdf",
		"ATTACH;ENCODING=BASE64;VALUE=BINARY:AAEC",
		"RELATED-TO:parent@example.com",
		"REQUEST-STATUS:2.0;Success",
	} {
		r, ok := Parse([]byte(cal(evt(
			"DTSTART:20270618T100000Z\r\nSUMMARY:Metadata\r\n" + meta + "\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Fatalf("%s: events=%d refusals=%+v", meta, len(r.Events), r.Refusals)
		}
	}
}

func TestUnsupportedStatusRefuses(t *testing.T) {
	for _, value := range []string{"CANCELLED", "cancelled", "NEEDS-ACTION", "X-GONE", ""} {
		r, ok := Parse([]byte(cal(evt(
			"DTSTART:20270618T100000Z\r\nSTATUS:" + value + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "status" {
			t.Fatalf("STATUS %q: events=%d refusals=%+v", value, len(r.Events), r.Refusals)
		}
	}
}

func TestMixedFileHonoursPrefix(t *testing.T) {
	r, ok := Parse([]byte(cal(
		evt("DTSTART:20270615T143000Z\r\nSUMMARY:one\r\n") +
			evt("DTSTART:20270618T100000Z\r\nRRULE:FREQ=YEARLY\r\n") +
			evt("DTSTART:20270616T090000Z\r\nSUMMARY:two\r\nRRULE:FREQ=DAILY\r\n"))))
	if !ok || r.Total != 3 || len(r.Events) != 2 || len(r.Refusals) != 1 || r.Refusals[0].Why != "rrule" {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	if r.Events[0].Summary != "one" || r.Events[1].Summary != "two" || r.Events[1].Rule.Freq != FreqDaily {
		t.Fatalf("events=%+v", r.Events)
	}
}

func TestFoldedSummaryAndNestedValarm(t *testing.T) {
	r, ok := Parse([]byte(cal(evt(
		"DTSTART:20270615T143000Z\r\n" +
			"SUMMARY:A very long summary that an exporter fold\r\n" +
			" ed at the seventy-five column bound\r\n" +
			"BEGIN:VALARM\r\nTRIGGER:-PT15M\r\nEND:VALARM\r\n" +
			"DTEND:20270615T150000Z\r\n"))))
	if !ok || len(r.Events) != 1 || !r.Events[0].HasEnd ||
		!strings.Contains(r.Events[0].Summary, "folded at") {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
}

func TestSummaryEscapes(t *testing.T) {
	r, ok := Parse([]byte(cal(evt(
		"DTSTART:20270615T143000Z\r\n" +
			"SUMMARY:Dentist\\, 3rd floor\\; bring card\\nnotes\r\n"))))
	if !ok || len(r.Events) != 1 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	if got, want := r.Events[0].Summary, "Dentist, 3rd floor; bring card notes"; got != want {
		t.Fatalf("summary=%q want %q", got, want)
	}
}

func TestTruncationCounted(t *testing.T) {
	var b strings.Builder
	b.WriteString("BEGIN:VCALENDAR\r\n")
	for i := 0; i < MaxEvents+3; i++ {
		b.WriteString(evt("DTSTART:20270615T143000Z\r\nSUMMARY:e\r\n"))
	}
	b.WriteString("END:VCALENDAR\r\n")
	r, ok := Parse([]byte(b.String()))
	if !ok || r.Total != MaxEvents+3 || len(r.Events) != MaxEvents {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
}

func TestNotVCalendar(t *testing.T) {
	if _, ok := Parse([]byte("hello world\n")); ok {
		t.Fatal("plain text parsed as vcalendar")
	}
	if _, ok := Parse([]byte(cal(""))); ok {
		t.Fatal("empty vcalendar parsed")
	}
}

func TestEmitRoundTrips(t *testing.T) {
	ex := Stamp{Wall: 1813136400, TZID: "America/New_York"}
	evs := []Event{
		{Summary: "Quarterly sync",
			Start: Stamp{Wall: 1813069800, UTC: true}, HasStart: true,
			End: Stamp{Wall: 1813073400, UTC: true}, HasEnd: true},
		{Summary: "Daily standup",
			Start: Stamp{Wall: 1813136400, UTC: true}, HasStart: true,
			Rule: Rule{Freq: FreqDaily}, Off: true, NextAt: 1813136400, HasNext: true},
		{Summary: "Weekly TZID",
			Start: Stamp{Wall: 1813136400, TZID: "America/New_York"}, HasStart: true,
			Rule:    Rule{Freq: FreqWeekly, WeekdayMask: 1 << 2, Count: 4},
			ExDates: []Stamp{ex}},
		{Summary: "All day", Start: Stamp{Wall: 1813190400, Date: true}, HasStart: true},
		{Start: Stamp{Wall: 0, UTC: true}, HasStart: true},
	}
	// Make the weekly rule synchronized: 1813136400 is 2027-06-16, a Wednesday.
	evs[2].Rule.WeekdayMask = 1 << 3
	evs[2].ExDates[0] = evs[2].Start
	b, ok := Emit(evs)
	if !ok {
		t.Fatal("Emit refused the honoured set")
	}
	r, ok := Parse(b)
	if !ok || r.Total != len(evs) || len(r.Events) != len(evs) || len(r.Refusals) != 0 {
		t.Fatalf("re-parse r=%+v ok=%v", r, ok)
	}
	if !reflect.DeepEqual(r.Events, evs) {
		t.Fatalf("round-trip events = %#v, want %#v", r.Events, evs)
	}
}

func TestEmitShape(t *testing.T) {
	b, ok := Emit([]Event{{
		Summary: "Wake up",
		Start:   Stamp{Wall: 1813136400, UTC: true}, HasStart: true,
		Rule: Rule{Freq: FreqDaily},
	}})
	if !ok {
		t.Fatal("Emit refused a daily event")
	}
	want := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//VirelaiOS//ical//EN\r\n" +
		"BEGIN:VEVENT\r\nDTSTART:20270616T090000Z\r\nSUMMARY:Wake up\r\n" +
		"RRULE:FREQ=DAILY\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
	if string(b) != want {
		t.Fatalf("Emit = %q, want %q", b, want)
	}
}

func TestEmitRefusals(t *testing.T) {
	if _, ok := Emit(make([]Event, MaxEvents+1)); ok {
		t.Fatal("Emit accepted a document past MaxEvents")
	}
	for name, ev := range map[string]Event{
		"negative-wall": {Start: Stamp{Wall: -1, UTC: true}, HasStart: true},
		"far-year":      {Start: Stamp{Wall: 253402300800, UTC: true}, HasStart: true},
		"newline":       {Summary: "a\nb", Start: Stamp{Wall: 1}, HasStart: true},
		"tab":           {Summary: "a\tb", Start: Stamp{Wall: 1}, HasStart: true},
		"bad-end":       {Start: Stamp{Wall: 1}, HasStart: true, End: Stamp{Wall: -1}, HasEnd: true},
		"unsynced-rule": {Start: Stamp{Wall: 1813069800, UTC: true}, HasStart: true,
			Rule: Rule{Freq: FreqWeekly, WeekdayMask: 1 << 1}},
	} {
		if b, ok := Emit([]Event{ev}); ok {
			t.Fatalf("%s: Emit produced %q", name, b)
		}
	}
}

func TestExpandWeeklyTZIDAcrossDST(t *testing.T) {
	// Monday 2027-03-01 09:00 New York. The expansion crosses the US spring
	// forward transition on 2027-03-14; every occurrence remains 09:00 wall.
	ev := Event{Start: Stamp{Wall: wallOf(2027, 3, 1, 9, 0), TZID: "America/New_York"}, HasStart: true,
		Rule: Rule{Freq: FreqWeekly, WeekdayMask: 1 << 1, Count: 4}}
	occ, trunc := Expand(ev, 0, 2000000000, clockfmt.UTC, 4)
	if trunc || len(occ) != 4 {
		t.Fatalf("occ=%+v trunc=%v", occ, trunc)
	}
	z, _ := clockfmt.Parse("America/New_York")
	for i, o := range occ {
		c := clockfmt.At(o.At, z)
		if c.Hour != 9 || c.Minute != 0 {
			t.Fatalf("occurrence %d civil=%+v at=%d", i, c, o.At)
		}
	}
	if occ[1].At-occ[0].At != 7*86400 || occ[2].At-occ[1].At != 6*86400+23*3600 {
		// Week two is exactly 7d; week three is one real hour shorter across spring forward.
		t.Fatalf("dst deltas=%d,%d", occ[1].At-occ[0].At, occ[2].At-occ[1].At)
	}
}

func TestExpandMonthlyNegativeAndExDate(t *testing.T) {
	// Last day of each month at 08:30 UTC; the February occurrence is excluded.
	ev := Event{Start: Stamp{Wall: wallOf(2027, 1, 31, 8, 30), UTC: true}, HasStart: true,
		Rule:    Rule{Freq: FreqMonthly, MonthDayMask: monthDayBit(-1), Count: 3},
		ExDates: []Stamp{{Wall: wallOf(2027, 2, 28, 8, 30), UTC: true}}}
	occ, trunc := Expand(ev, 0, wallOf(2027, 5, 1, 0, 0), clockfmt.UTC, 4)
	if trunc || len(occ) != 2 {
		t.Fatalf("occ=%+v trunc=%v", occ, trunc)
	}
	if occ[0].Wall != wallOf(2027, 1, 31, 8, 30) || occ[1].Wall != wallOf(2027, 3, 31, 8, 30) {
		t.Fatalf("occ walls=%d,%d", occ[0].Wall, occ[1].Wall)
	}
}

func TestExpandAllDayAndWindowBound(t *testing.T) {
	ev := Event{Start: Stamp{Wall: wallOf(2027, 6, 1, 0, 0), Date: true}, HasStart: true}
	occ, trunc := Expand(ev, wallOf(2027, 5, 1, 0, 0), wallOf(2027, 7, 1, 0, 0), clockfmt.UTC, 1)
	if trunc || len(occ) != 1 || occ[0].Wall != ev.Start.Wall {
		t.Fatalf("all-day occ=%+v trunc=%v", occ, trunc)
	}
	daily := Event{Start: ev.Start, HasStart: true, Rule: Rule{Freq: FreqDaily}}
	occ, trunc = Expand(daily, wallOf(2027, 6, 1, 0, 0), wallOf(2028, 6, 1, 0, 0), clockfmt.UTC, 3)
	if !trunc || len(occ) != 3 {
		t.Fatalf("bounded daily len=%d trunc=%v", len(occ), trunc)
	}
}

func TestExpandCountIncludesDTSTART(t *testing.T) {
	ev := Event{Start: Stamp{Wall: wallOf(2027, 6, 1, 9, 0), UTC: true}, HasStart: true,
		Rule: Rule{Freq: FreqDaily, Count: 2}}
	occ, _ := Expand(ev, 0, wallOf(2027, 7, 1, 0, 0), clockfmt.UTC, 8)
	if len(occ) != 2 || occ[0].Wall != ev.Start.Wall || occ[1].Wall != ev.Start.Wall+86400 {
		t.Fatalf("count occurrences=%+v", occ)
	}
}

func wallOf(y, mo, d, h, mi int) int64 {
	return clockfmt.Wall(clockfmt.Civil{Year: y, Month: mo, Day: d, Hour: h, Minute: mi})
}

// TestMeasuredCapacity pins the persistence-cost measurement recorded on
// #4120. The fixture maximizes the accepted shape at once: the longest
// curated TZID, a 48-byte summary that escapes to 96, DTEND, the longest
// bounded BYMONTHDAY spelling, UNTIL (longer than COUNT), sixteen TZID
// EXDATEs, and all three store extension properties. Observed v2 cost:
// 1436 bytes for a one-event document, 1360 incremental bytes per event,
// and 43596 bytes for the 32-event store bound.
func TestMeasuredCapacity(t *testing.T) {
	mask := uint64(0)
	for _, d := range []int{-1, -2, -3, -4, -5, -6, -7, -8} {
		mask |= monthDayBit(d)
	}
	tz := "America/Argentina/Buenos_Aires"
	st := Stamp{Wall: wallOf(2027, 1, 31, 9, 0), TZID: tz}
	xs := make([]Stamp, MaxExDates)
	for i := range xs {
		xs[i] = Stamp{Wall: wallOf(2027, 2, i+1, 9, 0), TZID: tz}
	}
	ev := Event{
		Summary: strings.Repeat(",", 48),
		Start:   st, HasStart: true,
		End: Stamp{Wall: st.Wall + 3600, TZID: tz}, HasEnd: true,
		Rule: Rule{Freq: FreqMonthly, MonthDayMask: mask,
			Until: Stamp{Wall: wallOf(9999, 12, 31, 23, 59), UTC: true}, HasUntil: true},
		ExDates: xs, Off: true,
		NextAt: 253402300799, HasNext: true,
		EditHHMM: 2359, HasEditHHMM: true,
	}
	one, ok := Emit([]Event{ev})
	if !ok {
		t.Fatal("capacity fixture must be inside the accepted subset")
	}
	evs := make([]Event, MaxEvents)
	for i := range evs {
		evs[i] = ev
	}
	full, ok := Emit(evs)
	if !ok {
		t.Fatal("capacity fixture at MaxEvents must emit")
	}
	if len(one) != 1436 || len(full) != 43596 {
		t.Fatalf("measured capacity one=%d full=%d, want 1436/43596", len(one), len(full))
	}
	if per := (len(full) - len(one)) / (MaxEvents - 1); per != 1360 {
		t.Fatalf("incremental bytes/event=%d, want 1360", per)
	}
}
