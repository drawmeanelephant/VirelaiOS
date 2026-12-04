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

func TestCalendarLevelSemanticsClassified(t *testing.T) {
	event := evt("DTSTART:20270618T100000Z\r\nSUMMARY:Wrapped\r\n")
	cases := []struct {
		name   string
		props  string
		why    string
		accept bool
	}{
		{"method-request", "VERSION:2.0\r\nPRODID:-//t//EN\r\nMETHOD:REQUEST\r\n", "method", false},
		{"method-cancel", "VERSION:2.0\r\nPRODID:-//t//EN\r\nMETHOD:CANCEL\r\n", "method", false},
		{"calscale-chinese", "VERSION:2.0\r\nPRODID:-//t//EN\r\nCALSCALE:CHINESE\r\n", "calscale", false},
		{"version-1", "VERSION:1.0\r\nPRODID:-//t//EN\r\n", "version", false},
		{"version-garbage", "VERSION:garbage\r\nPRODID:-//t//EN\r\n", "version", false},
		{"version-missing", "PRODID:-//t//EN\r\n", "version", false},
		{"calendar-extension", "VERSION:2.0\r\nPRODID:-//t//EN\r\nX-WR-CALNAME:Home\r\n", "calendar-property", false},
		{"gregorian", "VERSION:2.0\r\nPRODID:-//t//EN\r\nCALSCALE:GREGORIAN\r\n", "", true},
	}
	for _, c := range cases {
		doc := "BEGIN:VCALENDAR\r\n" + c.props + event + "END:VCALENDAR\r\n"
		r, ok := Parse([]byte(doc))
		if !ok || r.Total != 1 {
			t.Fatalf("%s: r=%+v ok=%v", c.name, r, ok)
		}
		if c.accept {
			if len(r.Events) != 1 || len(r.Refusals) != 0 {
				t.Fatalf("%s: events=%d refusals=%+v, want accepted", c.name, len(r.Events), r.Refusals)
			}
			continue
		}
		if len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != c.why {
			t.Fatalf("%s: events=%d refusals=%+v, want refusal %s", c.name, len(r.Events), r.Refusals, c.why)
		}
	}

	// Calendar properties have no ordering privilege: a METHOD after the
	// event still changes the meaning of the whole object.
	doc := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//t//EN\r\n" +
		event + "METHOD:REQUEST\r\nEND:VCALENDAR\r\n"
	r, ok := Parse([]byte(doc))
	if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "method" {
		t.Fatalf("trailing METHOD: r=%+v ok=%v", r, ok)
	}

	// Sequential objects carry independent wrapper classifications.
	multi := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nMETHOD:CANCEL\r\n" + event + "END:VCALENDAR\r\n" +
		"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nCALSCALE:CHINESE\r\n" + event + "END:VCALENDAR\r\n" +
		"BEGIN:VCALENDAR\r\nVERSION:1.0\r\n" + event + "END:VCALENDAR\r\n"
	r, ok = Parse([]byte(multi))
	if !ok || r.Total != 3 || len(r.Events) != 0 || len(r.Refusals) != 3 {
		t.Fatalf("sequential wrappers: r=%+v ok=%v", r, ok)
	}
	for i, why := range []string{"method", "calscale", "version"} {
		if r.Refusals[i].Why != why {
			t.Fatalf("sequential wrapper refusal %d = %+v, want %s", i, r.Refusals, why)
		}
	}
}

func TestExDateCanonicalTemporalIdentity(t *testing.T) {
	doc := func(exdates ...string) string {
		body := "DTSTART;TZID=America/New_York:20270301T090000\r\n" +
			"RRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=4\r\n"
		for _, x := range exdates {
			body += x + "\r\n"
		}
		return cal(evt(body))
	}

	// The same civil reading in two different zones names two different
	// instants; neither is a duplicate of the other.
	r, ok := Parse([]byte(doc(
		"EXDATE;TZID=America/New_York:20270308T090000",
		"EXDATE;TZID=Europe/Berlin:20270308T090000")))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("same-wall distinct zones: r=%+v ok=%v", r, ok)
	}
	if len(r.Events[0].ExDates) != 2 {
		t.Fatalf("same-wall distinct zones canonicalized to %d entries, want 2", len(r.Events[0].ExDates))
	}

	// 2027-03-08 09:00 in New York is 14:00Z before the US spring
	// transition. Those two spellings are one exception instant, not two.
	r, ok = Parse([]byte(doc(
		"EXDATE:20270308T140000Z",
		"EXDATE;TZID=America/New_York:20270308T090000")))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("instant aliases: r=%+v ok=%v", r, ok)
	}
	if len(r.Events[0].ExDates) != 1 {
		t.Fatalf("instant aliases canonicalized to %d entries, want 1", len(r.Events[0].ExDates))
	}
	occ, trunc := Expand(r.Events[0], 0, wallOf(2027, 4, 1, 0, 0), clockfmt.UTC, 8)
	if trunc || len(occ) != 3 {
		t.Fatalf("alias expansion occ=%+v trunc=%v", occ, trunc)
	}
	for _, o := range occ {
		if o.Wall == wallOf(2027, 3, 8, 9, 0) {
			t.Fatalf("aliased exception did not exclude its occurrence: %+v", occ)
		}
	}

	// Parse's floating reference zone is UTC. There, a floating stamp and
	// the same UTC spelling are the same exception instant as well.
	floating := cal(evt(
		"DTSTART:20270301T140000Z\r\nRRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=4\r\n" +
			"EXDATE:20270308T140000Z\r\nEXDATE:20270308T140000\r\n"))
	r, ok = Parse([]byte(floating))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("floating/UTC aliases: r=%+v ok=%v", r, ok)
	}
	if len(r.Events[0].ExDates) != 1 {
		t.Fatalf("floating/UTC aliases canonicalized to %d entries, want 1", len(r.Events[0].ExDates))
	}
}

func TestSingularEventPropertiesRefuseDuplicates(t *testing.T) {
	for _, c := range []struct {
		name string
		line string
		why  string
	}{
		{"dtstart", "DTSTART:20270618T100000Z\r\nDTSTART:20270618T110000Z\r\n", "dtstart"},
		{"dtend", "DTSTART:20270618T100000Z\r\nDTEND:20270618T110000Z\r\nDTEND:20270618T120000Z\r\n", "dtend"},
		{"summary", "DTSTART:20270618T100000Z\r\nSUMMARY:first\r\nSUMMARY:second\r\n", "property"},
		{"rrule", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=DAILY;COUNT=2\r\nRRULE:FREQ=DAILY;COUNT=3\r\n", "rrule"},
		{"x-virelai-off", "DTSTART:20270618T100000Z\r\nX-VIRELAI-OFF:TRUE\r\nX-VIRELAI-OFF:FALSE\r\n", "x-virelai"},
		{"x-virelai-next", "DTSTART:20270618T100000Z\r\nX-VIRELAI-NEXT:1\r\nX-VIRELAI-NEXT:2\r\n", "x-virelai"},
		{"x-virelai-hhmm", "DTSTART:20270618T100000Z\r\nX-VIRELAI-HHMM:0900\r\nX-VIRELAI-HHMM:1000\r\n", "x-virelai"},
	} {
		r, ok := Parse([]byte(cal(evt(c.line))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != c.why {
			t.Errorf("%s duplicate: events=%d refusals=%+v, want %s", c.name, len(r.Events), r.Refusals, c.why)
		}
	}
}

func TestExDateFloatingIdentityUsesTheParseZone(t *testing.T) {
	doc := cal(evt(
		"DTSTART:20270301T090000\r\nRRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=4\r\n" +
			"EXDATE:20270308T140000Z\r\nEXDATE:20270308T090000\r\n"))
	ny, okZone := clockfmt.Parse("America/New_York")
	if !okZone {
		t.Fatal("America/New_York missing from curated zones")
	}
	r, ok := ParseInZone([]byte(doc), ny)
	if !ok || len(r.Events) != 1 || len(r.Events[0].ExDates) != 1 {
		t.Fatalf("New York floating/UTC aliases: r=%+v ok=%v", r, ok)
	}
	r, ok = ParseInZone([]byte(doc), clockfmt.UTC)
	if !ok || len(r.Events) != 1 || len(r.Events[0].ExDates) != 2 {
		t.Fatalf("UTC distinct floating/UTC exceptions: r=%+v ok=%v", r, ok)
	}
}

func TestRFC5545PropertyUniverseIsExplicitlyClassified(t *testing.T) {
	wantNames := []string{
		"ACTION", "ATTACH", "ATTENDEE", "CALSCALE", "CATEGORIES", "CLASS",
		"COMMENT", "COMPLETED", "CONTACT", "CREATED", "DESCRIPTION", "DTEND",
		"DTSTAMP", "DTSTART", "DUE", "DURATION", "EXDATE", "FREEBUSY", "GEO",
		"LAST-MODIFIED", "LOCATION", "METHOD", "ORGANIZER", "PERCENT-COMPLETE",
		"PRIORITY", "PRODID", "RDATE", "RECURRENCE-ID", "RELATED-TO", "REPEAT",
		"REQUEST-STATUS", "RESOURCES", "RRULE", "SEQUENCE", "STATUS", "SUMMARY",
		"TRANSP", "TRIGGER", "TZID", "TZNAME", "TZOFFSETFROM", "TZOFFSETTO",
		"TZURL", "UID", "URL", "VERSION",
	}
	if len(wantNames) != 46 {
		t.Fatalf("test census drifted: %d names, want RFC 5545's 46", len(wantNames))
	}
	if len(rfc5545Properties) != len(wantNames) {
		t.Fatalf("implementation census has %d entries, want %d", len(rfc5545Properties), len(wantNames))
	}
	calendar, event, outside := 0, 0, 0
	for _, name := range wantNames {
		spec, ok := rfc5545Properties[name]
		if !ok {
			t.Errorf("%s missing from implementation census", name)
			continue
		}
		if spec.disposition == propertyUnclassified || spec.reason == "" {
			t.Errorf("%s is not explicitly classified with a reason: %+v", name, spec)
		}
		if spec.disposition == propertyRefuse && spec.refusal == "" {
			t.Errorf("%s refuses without a named refusal", name)
		}
		switch {
		case spec.calendar:
			calendar++
		case spec.event:
			event++
		default:
			outside++
		}
	}
	if calendar != 4 || event != 30 || outside != 12 {
		t.Fatalf("census scopes calendar/event/outside = %d/%d/%d, want 4/30/12", calendar, event, outside)
	}
	if len(extensionPropertyClassifications) != 4 {
		t.Fatalf("extension census has %d entries, want EXRULE + three X-VIRELAI properties", len(extensionPropertyClassifications))
	}
	for _, name := range []string{"EXRULE", "X-VIRELAI-OFF", "X-VIRELAI-NEXT", "X-VIRELAI-HHMM"} {
		spec, ok := extensionPropertyClassifications[name]
		if !ok || !spec.event || spec.disposition == propertyUnclassified || spec.reason == "" {
			t.Fatalf("extension %s classification = %+v, ok=%v", name, spec, ok)
		}
	}
}

func TestRFC5545VEVENTPropertyUniverseBehavior(t *testing.T) {
	base := "DTSTART:20270618T100000Z\r\n"
	accepted := []string{
		"ATTACH:https://example.com/agenda.pdf",
		"ATTENDEE:mailto:attendee@example.com",
		"CATEGORIES:BUSINESS",
		"CLASS:PUBLIC",
		"COMMENT:occurrence-neutral note",
		"CONTACT:mailto:contact@example.com",
		"CREATED:20270601T000000Z",
		"DESCRIPTION:longer foreign metadata",
		"DTSTAMP:20270601T000000Z",
		"GEO:37.386013;-122.082932",
		"LAST-MODIFIED:20270601T000000Z",
		"LOCATION:room 4",
		"ORGANIZER:mailto:organizer@example.com",
		"PRIORITY:5",
		"RELATED-TO:parent@example.com",
		"REQUEST-STATUS:2.0;Success",
		"RESOURCES:projector",
		"SEQUENCE:2",
		"STATUS:CONFIRMED",
		"TRANSP:OPAQUE",
		"UID:uid-1@example.com",
		"URL:https://example.com/event",
	}
	for _, line := range accepted {
		r, ok := Parse([]byte(cal(evt(base + line + "\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("%s: events=%d refusals=%+v, want accept-skip", line, len(r.Events), r.Refusals)
		}
	}

	preserved := []struct {
		line string
		ok   func(Event) bool
	}{
		{"DTEND:20270618T110000Z", func(ev Event) bool { return ev.HasEnd }},
		{"SUMMARY:visible row", func(ev Event) bool { return ev.Summary == "visible row" }},
		{"RRULE:FREQ=DAILY;COUNT=2", func(ev Event) bool { return ev.Rule.Freq == FreqDaily && ev.Rule.Count == 2 }},
		{"EXDATE:20270619T100000Z", func(ev Event) bool { return len(ev.ExDates) == 1 }},
	}
	for _, c := range preserved {
		r, ok := Parse([]byte(cal(evt(base + c.line + "\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 || !c.ok(r.Events[0]) {
			t.Errorf("%s: r=%+v ok=%v, want accept-preserve", c.line, r, ok)
		}
	}

	refused := []struct {
		line string
		why  string
	}{
		{"DURATION:PT1H", "duration"},
		{"RDATE:20270619T100000Z", "rdate"},
		{"RECURRENCE-ID:20270618T100000Z", "recurrence-id"},
		{"STATUS:CANCELLED", "status"},
		{"EXRULE:FREQ=WEEKLY", "exrule"},
		{"PERCENT-COMPLETE:50", "property"},
		{"COMPLETED:20270618T110000Z", "property"},
		{"DUE:20270618T110000Z", "property"},
		{"FREEBUSY:20270618T100000Z/20270618T110000Z", "property"},
		{"TZID:America/New_York", "property"},
		{"TZNAME:EST", "property"},
		{"TZOFFSETFROM:-0500", "property"},
		{"TZOFFSETTO:-0400", "property"},
		{"TZURL:https://example.com/tz", "property"},
		{"ACTION:DISPLAY", "property"},
		{"REPEAT:2", "property"},
		{"TRIGGER:-PT15M", "property"},
	}
	for _, c := range refused {
		r, ok := Parse([]byte(cal(evt(base + c.line + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != c.why {
			t.Errorf("%s: events=%d refusals=%+v, want %s", c.line, len(r.Events), r.Refusals, c.why)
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
	b.WriteString("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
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
