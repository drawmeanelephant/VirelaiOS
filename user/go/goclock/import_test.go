package main

// import_test.go — host pins for the M227c (#4120) import/export core:
// all-day, TZID and recurring VEVENTs become bounded rows, refusals stay
// named, and the persisted event shape re-exports and re-parses exactly.

import (
	"reflect"
	"strings"
	"testing"

	"virelai/clockfmt"
	"virelai/ical"
)

const testICS = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" +
	"BEGIN:VEVENT\r\nDTSTART:20270615T143000Z\r\nDTEND:20270615T153000Z\r\nSUMMARY:Quarterly sync\r\nEND:VEVENT\r\n" +
	"BEGIN:VEVENT\r\nDTSTART:20270616T090000Z\r\nSUMMARY:Daily standup\r\nRRULE:FREQ=DAILY\r\nEND:VEVENT\r\n" +
	"BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270617\r\nSUMMARY:All-day thing\r\nEND:VEVENT\r\n" +
	"END:VCALENDAR\r\n"

func TestImportIntoLandsNewShapes(t *testing.T) {
	out := importInto(nil, []byte(testICS), 1_700_000_000, clockfmt.UTC)
	if !out.ok || out.added != 3 || out.refused != 0 || len(out.list) != 3 {
		t.Fatalf("out=%+v", out)
	}
	a0 := out.list[0]
	if !a0.Event.HasNext || a0.Event.NextAt != 1813069800 || a0.HHMM != 1430 ||
		a0.Event.Rule.Freq != ical.FreqNone || a0.Event.Off || a0.Event.Summary != "Quarterly sync" {
		t.Fatalf("row0=%+v", a0)
	}
	a1 := out.list[1]
	if a1.Event.NextAt != 1813136400 || a1.HHMM != 900 || a1.Event.Rule.Freq != ical.FreqDaily ||
		a1.Event.Off || a1.Event.Summary != "Daily standup" {
		t.Fatalf("row1=%+v", a1)
	}
	a2 := out.list[2]
	if !a2.Event.Start.Date || a2.HHMM != -1 || a2.Event.NextAt != 1813190400 {
		t.Fatalf("all-day row=%+v", a2)
	}
	joined := strings.Join(out.lines, "\n")
	for _, want := range []string{
		"import 14:30 once Quarterly sync",
		"import 09:00 daily Daily standup",
		"import --:-- all-day All-day thing",
	} {
		if !strings.Contains(joined, want) {
			t.Fatalf("lines missing %q:\n%s", want, joined)
		}
	}
}

func TestImportTZIDWeeklyKeepsZoneAndRule(t *testing.T) {
	ics := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n" +
		"DTSTART;TZID=America/New_York:20270301T090000\r\n" +
		"SUMMARY:Weekly sync\r\nRRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=6\r\n" +
		"END:VEVENT\r\nEND:VCALENDAR\r\n"
	out := importInto(nil, []byte(ics), 1_700_000_000, clockfmt.UTC)
	if !out.ok || out.added != 1 || len(out.list) != 1 {
		t.Fatalf("out=%+v", out)
	}
	ev := out.list[0].Event
	if ev.Start.TZID != "America/New_York" || ev.Rule.Freq != ical.FreqWeekly ||
		ev.Rule.Count != 6 || !ev.HasNext {
		t.Fatalf("event=%+v", ev)
	}
	if !strings.Contains(out.lines[0], "import 09:00 weekly Weekly sync") {
		t.Fatalf("line=%q", out.lines[0])
	}
}

func TestImportIntoMergesWithExisting(t *testing.T) {
	existing := alarmFromEvent(ical.Event{
		Summary: "Quarterly sync",
		Start:   ical.Stamp{Wall: 1813069800, UTC: true}, HasStart: true,
		End: ical.Stamp{Wall: 1813073400, UTC: true}, HasEnd: true,
	})
	out := importInto([]Alarm{existing}, []byte(testICS), 1_700_000_000, clockfmt.UTC)
	if !out.ok || out.added != 2 || out.refused != 1 {
		t.Fatalf("out=%+v", out)
	}
	if len(out.list) != 3 || !reflect.DeepEqual(out.list[0], existing) {
		t.Fatalf("list=%+v", out.list)
	}
	if !strings.Contains(strings.Join(out.lines, "\n"), "import refused dup") {
		t.Fatalf("lines=%v", out.lines)
	}
}

// Distinct events may occupy the same instant. The duplicate key is the
// immutable event content, not the mutable next-fire cursor: here the
// daily row's next occurrence and the independent one-shot both land at
// 2027-06-02 09:00Z, and both must import.
func TestImportSimultaneousDistinctEvents(t *testing.T) {
	ics := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" +
		"BEGIN:VEVENT\r\nDTSTART:20270601T090000Z\r\nSUMMARY:Daily\r\nRRULE:FREQ=DAILY\r\nEND:VEVENT\r\n" +
		"BEGIN:VEVENT\r\nDTSTART:20270602T090000Z\r\nSUMMARY:One off\r\nEND:VEVENT\r\n" +
		"END:VCALENDAR\r\n"
	out := importInto(nil, []byte(ics), 1811851200, clockfmt.UTC)
	if !out.ok || out.added != 2 || out.refused != 0 || len(out.list) != 2 {
		t.Fatalf("out=%+v", out)
	}
	if out.list[0].Event.NextAt != 1811926800 || out.list[1].Event.NextAt != 1811926800 {
		t.Fatalf("probe cursors = %d/%d, want both 1811926800",
			out.list[0].Event.NextAt, out.list[1].Event.NextAt)
	}
	// Cursor advancement is scheduling state, not a new event identity:
	// re-importing the same document still names both rows duplicates.
	out.list[0].Event.NextAt += 86400
	again := importInto(out.list, []byte(ics), 1811851200, clockfmt.UTC)
	if !again.ok || again.added != 0 || again.refused != 2 {
		t.Fatalf("reimport=%+v", again)
	}
}

func TestImportIdentityCanonicalizesExDateOrder(t *testing.T) {
	doc := func(exdates string) string {
		return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n" +
			"DTSTART:20270301T090000Z\r\nSUMMARY:Weekly sync\r\n" +
			"RRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=6\r\n" +
			"EXDATE:" + exdates + "\r\n" +
			"END:VEVENT\r\nEND:VCALENDAR\r\n"
	}
	firstDoc := doc("20270308T090000Z,20270315T090000Z")
	reversedDoc := doc("20270315T090000Z,20270308T090000Z")
	first := importInto(nil, []byte(firstDoc), 1_700_000_000, clockfmt.UTC)
	if !first.ok || first.added != 1 || len(first.list) != 1 {
		t.Fatalf("first=%+v", first)
	}
	reversed, ok := ical.Parse([]byte(reversedDoc))
	if !ok || len(reversed.Events) != 1 {
		t.Fatalf("reversed parse=%+v ok=%v", reversed, ok)
	}
	before, truncBefore := ical.Expand(first.list[0].Event, 0, 1816000000, clockfmt.UTC, 8)
	after, truncAfter := ical.Expand(reversed.Events[0], 0, 1816000000, clockfmt.UTC, 8)
	if truncBefore || truncAfter || !reflect.DeepEqual(before, after) {
		t.Fatalf("reordered EXDATE expansions differ: %+v vs %+v", before, after)
	}
	again := importInto(first.list, []byte(reversedDoc), 1_700_000_000, clockfmt.UTC)
	if !again.ok || again.added != 0 || again.refused != 1 || len(again.list) != 1 {
		t.Fatalf("reordered reimport=%+v", again)
	}
	if !strings.Contains(strings.Join(again.lines, "\n"), "import refused dup") {
		t.Fatalf("reordered reimport lines=%v", again.lines)
	}
}

func TestImportIdentityCanonicalizesExDateInstants(t *testing.T) {
	doc := func(exdate string) string {
		return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n" +
			"DTSTART;TZID=America/New_York:20270301T090000\r\nSUMMARY:Weekly sync\r\n" +
			"RRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=6\r\n" +
			exdate + "\r\n" +
			"END:VEVENT\r\nEND:VCALENDAR\r\n"
	}
	utcAlias := doc("EXDATE:20270308T140000Z")
	nyAlias := doc("EXDATE;TZID=America/New_York:20270308T090000")
	berlinDistinct := doc("EXDATE;TZID=Europe/Berlin:20270308T090000")

	first := importInto(nil, []byte(utcAlias), 1_700_000_000, clockfmt.UTC)
	if !first.ok || first.added != 1 || len(first.list) != 1 {
		t.Fatalf("first=%+v", first)
	}
	again := importInto(first.list, []byte(nyAlias), 1_700_000_000, clockfmt.UTC)
	if !again.ok || again.added != 0 || again.refused != 1 ||
		!strings.Contains(strings.Join(again.lines, "\n"), "import refused dup") {
		t.Fatalf("UTC/New York alias reimport=%+v", again)
	}
	distinct := importInto(first.list, []byte(berlinDistinct), 1_700_000_000, clockfmt.UTC)
	if !distinct.ok || distinct.added != 1 || distinct.refused != 0 || len(distinct.list) != 2 {
		t.Fatalf("same-wall distinct-zone import=%+v", distinct)
	}
}

func TestImportIdentityCanonicalizesFloatingExDateInLocalZone(t *testing.T) {
	doc := func(exdate string) string {
		return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n" +
			"DTSTART:20270301T140000\r\nSUMMARY:Floating weekly\r\n" +
			"RRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=6\r\n" +
			exdate + "\r\n" +
			"END:VEVENT\r\nEND:VCALENDAR\r\n"
	}
	utcAlias := doc("EXDATE:20270308T140000Z")
	floatingAlias := doc("EXDATE:20270308T140000")
	first := importInto(nil, []byte(utcAlias), 1_700_000_000, clockfmt.UTC)
	if !first.ok || first.added != 1 || len(first.list) != 1 {
		t.Fatalf("first=%+v", first)
	}
	again := importInto(first.list, []byte(floatingAlias), 1_700_000_000, clockfmt.UTC)
	if !again.ok || again.added != 0 || again.refused != 1 ||
		!strings.Contains(strings.Join(again.lines, "\n"), "import refused dup") {
		t.Fatalf("floating/UTC alias reimport in UTC=%+v", again)
	}
}

func TestImportUnsupportedRowSummaryIsNamedRefusal(t *testing.T) {
	for name, line := range map[string]string{
		"newline": "SUMMARY:first\\nsecond",
		"tab":     "SUMMARY:first\tsecond",
		"long":    "SUMMARY:" + strings.Repeat("x", MaxSummary+1),
	} {
		doc := []byte("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//t//EN\r\nBEGIN:VEVENT\r\nDTSTART:20270618T100000Z\r\n" + line + "\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
		out := importInto(nil, doc, 1813310000, clockfmt.UTC)
		if !out.ok || out.added != 0 || out.refused != 1 || len(out.lines) != 1 || out.lines[0] != "import refused summary" {
			t.Errorf("%s: out=%+v, want one named summary refusal", name, out)
		}
	}
}

func TestImportIntoHonoursTheCap(t *testing.T) {
	list := make([]Alarm, MaxAlarms)
	out := importInto(list, []byte(testICS), 1_700_000_000, clockfmt.UTC)
	if !out.ok || out.added != 0 || out.refused != 3 || len(out.list) != MaxAlarms {
		t.Fatalf("out=%+v", out)
	}
	if n := strings.Count(strings.Join(out.lines, "\n"), "import refused full"); n != 3 {
		t.Fatalf("full refusals=%d lines=%v", n, out.lines)
	}
}

func TestImportIntoTruncationCounts(t *testing.T) {
	var b strings.Builder
	b.WriteString("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
	for i := 0; i < ical.MaxEvents+2; i++ {
		b.WriteString("BEGIN:VEVENT\r\nDTSTART:20270615T143000Z\r\nSUMMARY:e\r\nEND:VEVENT\r\n")
	}
	b.WriteString("END:VCALENDAR\r\n")
	out := importInto(nil, []byte(b.String()), 1_700_000_000, clockfmt.UTC)
	if !out.ok || out.added+out.refused == 0 {
		t.Fatalf("out=%+v", out)
	}
	if !strings.Contains(strings.Join(out.lines, "\n"), "import truncated n=") {
		t.Fatalf("no truncated line in %v", out.lines)
	}
}

func TestImportArgShapes(t *testing.T) {
	if _, _, ok := verbArg(); ok {
		t.Fatal("host argv claimed a verb")
	}
}

func TestExportBytesRoundTrips(t *testing.T) {
	list := []Alarm{
		utcAlarm(1813069800, 1430, false, true, "Quarterly sync"),
		utcAlarm(1813136400, 900, true, false, "Wake up"),
	}
	b, ok := exportBytes(list)
	if !ok {
		t.Fatal("exportBytes refused the store")
	}
	r, ok := ical.Parse(b)
	if !ok || len(r.Events) != len(list) || len(r.Refusals) != 0 {
		t.Fatalf("re-parse r=%+v ok=%v", r, ok)
	}
	for i, al := range list {
		ev := r.Events[i]
		if !ev.Start.UTC || ev.Start.Wall != al.Event.Start.Wall || ev.Rule.Freq != al.Event.Rule.Freq ||
			ev.Summary != al.Event.Summary || ev.Off != al.Event.Off || ev.NextAt != al.Event.NextAt {
			t.Fatalf("event %d = %+v, want %+v", i, ev, al.Event)
		}
	}
	s := string(b)
	for _, want := range []string{
		"DTSTART:20270615T143000Z", "SUMMARY:Quarterly sync",
		"RRULE:FREQ=DAILY", "SUMMARY:Wake up", "X-VIRELAI-OFF:TRUE",
	} {
		if !strings.Contains(s, want) {
			t.Fatalf("emitted file missing %q:\n%s", want, s)
		}
	}
}

func TestExportBytesRefusals(t *testing.T) {
	if b, ok := exportBytes(nil); ok {
		t.Fatalf("empty store emitted %q", b)
	}
	full := make([]Alarm, ical.MaxEvents+1)
	for i := range full {
		full[i] = utcAlarm(int64(i+1), 1, false, true, "")
	}
	if b, ok := exportBytes(full); ok {
		t.Fatalf("over-bound list emitted %d bytes", len(b))
	}
	bad := utcAlarm(1, 1, false, true, "")
	bad.Event.Start.Wall = -1
	if _, ok := exportBytes([]Alarm{bad}); ok {
		t.Fatal("a bad row must fail the whole export")
	}
}

func TestExportReimportTZIDWeeklyEqual(t *testing.T) {
	ics := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n" +
		"DTSTART;TZID=America/New_York:20270301T090000\r\n" +
		"SUMMARY:Weekly sync\r\nRRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=6\r\n" +
		"EXDATE;TZID=America/New_York:20270308T090000\r\n" +
		"END:VEVENT\r\nEND:VCALENDAR\r\n"
	first := importInto(nil, []byte(ics), 1_700_000_000, clockfmt.UTC)
	if !first.ok || len(first.list) != 1 {
		t.Fatalf("first=%+v", first)
	}
	b, ok := exportBytes(first.list)
	if !ok {
		t.Fatal("export refused imported weekly event")
	}
	second := importInto(nil, b, 1_700_000_000, clockfmt.UTC)
	if !second.ok || len(second.list) != 1 {
		t.Fatalf("second=%+v", second)
	}
	if !reflect.DeepEqual(second.list[0], first.list[0]) {
		t.Fatalf("reimport = %#v, want %#v", second.list[0], first.list[0])
	}
}
