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
	r, ok := Parse([]byte(cal(evt("DTSTART;VALUE=DATE:20270617\r\nSUMMARY:Conference\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	ev := r.Events[0]
	if !ev.Start.Date || ev.Start.Wall != int64(1813190400) {
		t.Fatalf("event=%+v", ev)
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

func TestValarmExtensionActionsAccepted(t *testing.T) {
	alarm := func(action string) string {
		return "BEGIN:VALARM\r\nACTION:" + action + "\r\nTRIGGER:-PT15M\r\nEND:VALARM\r\n"
	}
	for _, action := range []string{"AUDIO", "DISPLAY", "EMAIL", "X-CUSTOM", "IANA-THING", "emailx", "x-custom"} {
		doc := cal(evt("DTSTART:20270618T100000Z\r\n" + alarm(action)))
		r, ok := Parse([]byte(doc))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("ACTION %q: r=%+v ok=%v, want the containing event accepted", action, r, ok)
		}
	}
	for _, action := range []string{"", "X-CUSTOM X", "X-CUSTOM,X", "X-CUSTOM;X", "X-CUSTOM\"", "X-ſ"} {
		doc := cal(evt("DTSTART:20270618T100000Z\r\n" + alarm(action)))
		r, ok := Parse([]byte(doc))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("ACTION %q: r=%+v ok=%v, want one lexical refusal", action, r, ok)
		}
	}
}

func TestStampParametersAdmitOnlyValueTZIDAndOtherParam(t *testing.T) {
	body := func(prop, params string) string {
		zoned := strings.Contains(params, "TZID=")
		start := "DTSTART:20270618T100000Z\r\n"
		z := "Z"
		if zoned {
			start = "DTSTART;TZID=America/New_York:20270618T100000\r\n"
			z = ""
		}
		switch prop {
		case "DTSTART":
			return "DTSTART" + params + ":20270618T100000" + z + "\r\n"
		case "DTEND":
			return start + "DTEND" + params + ":20270618T110000" + z + "\r\n"
		default:
			return start + "EXDATE" + params + ":20270619T100000" + z + "\r\n"
		}
	}
	for _, prop := range []string{"DTSTART", "DTEND", "EXDATE"} {
		want := strings.ToLower(prop)
		for _, params := range []string{
			";X-OTHER=1",
			";IANA-THING=opaque",
			";VALUE=DATE-TIME;TZID=America/New_York;X-OTHER=1;IANA-THING=opaque",
		} {
			r, ok := Parse([]byte(cal(evt(body(prop, params)))))
			if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
				t.Errorf("%s%s: r=%+v ok=%v, want admitted/x/iana parameters accepted", prop, params, r, ok)
			}
		}
		for _, param := range []string{
			`ALTREP="cid:part1.0001@example.org"`,
			"CN=Foo",
			"CUTYPE=INDIVIDUAL",
			`DELEGATED-FROM="mailto:a@example.com"`,
			`DELEGATED-TO="mailto:a@example.com"`,
			`DIR="mailto:a@example.com"`,
			"ENCODING=BASE64",
			"FMTTYPE=text/plain",
			"FBTYPE=BUSY",
			"LANGUAGE=en",
			`MEMBER="mailto:a@example.com"`,
			"PARTSTAT=ACCEPTED",
			"RANGE=THISANDFUTURE",
			"RELATED=END",
			"RELTYPE=PARENT",
			"ROLE=CHAIR",
			"RSVP=TRUE",
			`SENT-BY="mailto:a@example.com"`,
			"cn=lowercase-folds",
		} {
			r, ok := Parse([]byte(cal(evt(body(prop, ";"+param)))))
			if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != want {
				t.Errorf("%s;%s: r=%+v ok=%v, want one %s refusal", prop, param, r, ok, want)
			}
		}
	}
}

func TestPreservedPropertyParameterGrammars(t *testing.T) {
	base := "DTSTART:20270618T100000Z\r\n"
	allStandard := []string{
		`ALTREP="cid:part1.0001@example.org"`,
		"CN=Foo",
		"CUTYPE=INDIVIDUAL",
		`DELEGATED-FROM="mailto:a@example.com"`,
		`DELEGATED-TO="mailto:a@example.com"`,
		`DIR="mailto:a@example.com"`,
		"ENCODING=BASE64",
		"FMTTYPE=text/plain",
		"FBTYPE=BUSY",
		"LANGUAGE=en",
		`MEMBER="mailto:a@example.com"`,
		"PARTSTAT=ACCEPTED",
		"RANGE=THISANDFUTURE",
		"RELATED=END",
		"RELTYPE=PARENT",
		"ROLE=CHAIR",
		"RSVP=TRUE",
		`SENT-BY="mailto:a@example.com"`,
		"TZID=America/New_York",
		"VALUE=TEXT",
	}

	accepted := []string{
		`SUMMARY;ALTREP="cid:part1.0001@example.org";LANGUAGE=en-US;X-OTHER=1;IANA-THING=opaque:Quarterly sync`,
		"SUMMARY;X-OTHER=1;X-OTHER=2;IANA-THING=a,b:Quarterly sync",
		"RRULE;X-OTHER=1;IANA-THING=opaque:FREQ=DAILY",
		"STATUS;X-OTHER=1;IANA-THING=opaque:CONFIRMED",
	}
	for _, line := range accepted {
		r, ok := Parse([]byte(cal(evt(base + line + "\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("accepted parameter grammar %q: events=%d refusals=%+v ok=%v", line, len(r.Events), r.Refusals, ok)
		}
	}

	summaryRefused := []string{
		"SUMMARY;CN=Foo:Quarterly sync",
		"SUMMARY;TZID=America/New_York:Quarterly sync",
		"SUMMARY;FMTTYPE=text/plain:Quarterly sync",
		"SUMMARY;LANGUAGE=en;LANGUAGE=fr:Quarterly sync",
		`SUMMARY;ALTREP="cid:one@example.org";ALTREP="cid:two@example.org":Quarterly sync`,
		"SUMMARY;ALTREP=cid:Quarterly sync",
		`SUMMARY;ALTREP="not a uri":Quarterly sync`,
		`SUMMARY;ALTREP="cid:one@example.org","cid:two@example.org":Quarterly sync`,
	}
	for _, line := range summaryRefused {
		r, ok := Parse([]byte(cal(evt(base + line + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "property" {
			t.Errorf("summary parameter grammar %q: events=%d refusals=%+v ok=%v, want one property refusal", line, len(r.Events), r.Refusals, ok)
		}
	}

	for _, param := range allStandard {
		for _, c := range []struct {
			line string
			why  string
		}{
			{"RRULE;" + param + ":FREQ=DAILY", "rrule"},
			{"STATUS;" + param + ":CONFIRMED", "status"},
		} {
			r, ok := Parse([]byte(cal(evt(base + c.line + "\r\n"))))
			if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != c.why {
				t.Errorf("parameter grammar %q: events=%d refusals=%+v ok=%v, want one %s refusal", c.line, len(r.Events), r.Refusals, ok, c.why)
			}
		}
	}
}

func TestParameterTextAllowsHTAB(t *testing.T) {
	r, ok := Parse([]byte(cal(evt("DTSTART;X-OTHER=a\tb:20270618T100000Z\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("HTAB in unquoted parameter text: events=%d refusals=%+v ok=%v", len(r.Events), r.Refusals, ok)
	}

	for _, c := range []string{"\x00", "\x01", "\x1f", "\x7f"} {
		r, ok := Parse([]byte(cal(evt("DTSTART;X-OTHER=a" + c + "b:20270618T100000Z\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("control byte %q in parameter text: events=%d refusals=%+v ok=%v, want one lexical refusal", c, len(r.Events), r.Refusals, ok)
		}
	}
}

func TestUnsupportedValueParametersRefuse(t *testing.T) {
	base := "DTSTART:20270618T100000Z\r\n"
	cases := []struct {
		name string
		body string
		why  string
	}{
		{"dtstart-period", "DTSTART;VALUE=PERIOD:20270618T100000Z\r\n", "dtstart"},
		{"dtstart-uri-date-shape", "DTSTART;VALUE=URI:20270618\r\n", "dtstart"},
		{"dtstart-date-value-with-time", "DTSTART;VALUE=DATE:20270618T100000Z\r\n", "dtstart"},
		{"dtstart-datetime-value-with-date", "DTSTART;VALUE=DATE-TIME:20270618\r\n", "dtstart"},
		{"dtstart-bare-date", "DTSTART:20270618\r\n", "dtstart"},
		{"dtend-bare-date", "DTSTART;VALUE=DATE:20270618\r\nDTEND:20270619\r\n", "dtend"},
		{"exdate-bare-date", "DTSTART;VALUE=DATE:20270618\r\nEXDATE:20270619\r\n", "exdate"},
		{"dtend-period", base + "DTEND;VALUE=PERIOD:20270618T110000Z\r\n", "dtend"},
		{"exdate-uri", base + "EXDATE;VALUE=URI:20270619T100000Z\r\n", "exdate"},
		{"rrule-value", base + "RRULE;VALUE=URI:FREQ=DAILY\r\n", "rrule"},
		{"summary-value", base + "SUMMARY;VALUE=URI:https://example.com/summary\r\n", "property"},
		{"extension-value", base + "X-VIRELAI-NEXT;VALUE=INTEGER:1\r\n", "x-virelai"},
	}
	for _, c := range cases {
		r, ok := Parse([]byte(cal(evt(c.body))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != c.why {
			t.Errorf("%s: events=%d refusals=%+v, want %s", c.name, len(r.Events), r.Refusals, c.why)
		}
	}
}

func TestLeapSecondStampRefusesRatherThanAliasing(t *testing.T) {
	for _, value := range []string{"20270618T105960Z", "19970630T235960Z"} {
		r, ok := Parse([]byte(cal(evt("DTSTART:" + value + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "dtstart" {
			t.Errorf("%s: events=%d refusals=%+v ok=%v, want leap-second refusal", value, len(r.Events), r.Refusals, ok)
		}
	}
}

func TestDateTimeLexicalGrammarIsExplicit(t *testing.T) {
	accepted := []string{
		"DTSTART:20270618T100000Z",
		"DTSTART:20270618T100000",
		"DTSTART;TZID=America/New_York:20270618T100000",
		"DTSTART;VALUE=DATE:20270618",
		"DTSTART:20280229T000000Z",
	}
	for _, line := range accepted {
		r, ok := Parse([]byte(cal(evt(line + "\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("accepted shape %q: events=%d refusals=%+v ok=%v", line, len(r.Events), r.Refusals, ok)
		}
	}

	refused := []struct {
		decision string
		line     string
	}{
		{"bare-date-is-not-default-datetime", "DTSTART:20270618"},
		{"date-digit-count-short", "DTSTART:2027068T100000Z"},
		{"date-digit-count-long", "DTSTART:202706180T100000Z"},
		{"time-digit-count-short", "DTSTART:20270618T10000Z"},
		{"time-digit-count-long", "DTSTART:20270618T1000000Z"},
		{"missing-time-designator", "DTSTART:20270618100000Z"},
		{"lowercase-time-designator", "DTSTART:20270618t100000Z"},
		{"lowercase-utc-designator", "DTSTART:20270618T100000z"},
		{"value-whitespace-is-significant", "DTSTART: 20270618T100000Z "},
		{"iso-zone-offset-is-not-datetime", "DTSTART:20270618T100000+0100"},
		{"month-zero", "DTSTART:20270018T100000Z"},
		{"month-thirteen", "DTSTART:20271318T100000Z"},
		{"day-zero", "DTSTART:20270600T100000Z"},
		{"day-thirty-two", "DTSTART:20270632T100000Z"},
		{"february-thirty", "DTSTART:20270230T100000Z"},
		{"february-twenty-nine-nonleap", "DTSTART:20270229T100000Z"},
		{"april-thirty-one", "DTSTART:20270431T100000Z"},
		{"hour-twenty-four", "DTSTART:20270618T240000Z"},
		{"hour-twenty-five", "DTSTART:20270618T250000Z"},
		{"minute-sixty", "DTSTART:20270618T106000Z"},
		{"minute-sixty-one", "DTSTART:20270618T106100Z"},
		{"second-sixty-one", "DTSTART:20270618T100061Z"},
		{"utc-z-with-tzid", "DTSTART;TZID=America/New_York:20270618T100000Z"},
	}
	for _, c := range refused {
		r, ok := Parse([]byte(cal(evt(c.line + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "dtstart" {
			t.Errorf("%s %q: events=%d refusals=%+v ok=%v, want dtstart refusal", c.decision, c.line, len(r.Events), r.Refusals, ok)
		}
	}
}

func TestUntilLexicalDomainIsExplicit(t *testing.T) {
	allDay := "DTSTART;VALUE=DATE:20270618\r\n"
	r, ok := Parse([]byte(cal(evt(allDay + "RRULE:FREQ=DAILY;UNTIL=20270620\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("valid DATE UNTIL in an all-day rule: r=%+v ok=%v", r, ok)
	}

	refused := []struct {
		decision string
		body     string
	}{
		{"until-month-thirteen", allDay + "RRULE:FREQ=DAILY;UNTIL=20271320\r\n"},
		{"until-february-thirty", allDay + "RRULE:FREQ=DAILY;UNTIL=20270230\r\n"},
		{"until-whitespace", allDay + "RRULE:FREQ=DAILY;UNTIL= 20270620\r\n"},
		{"until-lowercase-z", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=DAILY;UNTIL=20270620T100000z\r\n"},
		{"until-leap-second", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=DAILY;UNTIL=20270620T100060Z\r\n"},
		{"until-date-under-timed-start", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=DAILY;UNTIL=20270620\r\n"},
		{"until-datetime-under-date-start", allDay + "RRULE:FREQ=DAILY;UNTIL=20270620T000000Z\r\n"},
		{"until-floating-under-utc-start", "DTSTART:20270618T100000Z\r\nRRULE:FREQ=DAILY;UNTIL=20270620T100000\r\n"},
		{"rrule-outer-whitespace", "DTSTART:20270618T100000Z\r\nRRULE: FREQ=DAILY \r\n"},
	}
	for _, c := range refused {
		r, ok := Parse([]byte(cal(evt(c.body))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "rrule" {
			t.Errorf("%s: events=%d refusals=%+v ok=%v, want rrule refusal", c.decision, len(r.Events), r.Refusals, ok)
		}
	}
}

func TestValueDomainsOnConsumedProperties(t *testing.T) {
	good := cal(evt(
		"DTSTART;VALUE=DATE-TIME:20270618T100000Z\r\n" +
			"DTEND;VALUE=DATE-TIME:20270618T110000Z\r\n" +
			"SUMMARY:typed text\r\n" +
			"STATUS:CONFIRMED\r\n" +
			"RRULE:FREQ=DAILY;COUNT=2\r\n" +
			"EXDATE;VALUE=DATE-TIME:20270619T100000Z\r\n"))
	r, ok := Parse([]byte(good))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("explicit DATE-TIME stamps: r=%+v ok=%v", r, ok)
	}

	cases := []struct {
		name string
		doc  string
		why  string
	}{
		{"duplicate-value", cal(evt("DTSTART;VALUE=DATE-TIME;VALUE=DATE-TIME:20270618T100000Z\r\n")), "dtstart"},
		{"rrule-explicit-recur", cal(evt("DTSTART:20270618T100000Z\r\nRRULE;VALUE=RECUR:FREQ=DAILY\r\n")), "rrule"},
		{"summary-explicit-text", cal(evt("DTSTART:20270618T100000Z\r\nSUMMARY;VALUE=TEXT:typed text\r\n")), "property"},
		{"status-value", cal(evt("DTSTART:20270618T100000Z\r\nSTATUS;VALUE=URI:CONFIRMED\r\n")), "status"},
		{"status-explicit-text", cal(evt("DTSTART:20270618T100000Z\r\nSTATUS;VALUE=TEXT:CONFIRMED\r\n")), "status"},
		{"version-value", "BEGIN:VCALENDAR\r\nVERSION;VALUE=URI:2.0\r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n", "version"},
		{"version-explicit-text", "BEGIN:VCALENDAR\r\nVERSION;VALUE=TEXT:2.0\r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n", "version"},
		{"version-whitespace", "BEGIN:VCALENDAR\r\nVERSION: 2.0 \r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n", "version"},
		{"calscale-value", "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nCALSCALE;VALUE=URI:GREGORIAN\r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n", "calscale"},
		{"calscale-explicit-text", "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nCALSCALE;VALUE=TEXT:GREGORIAN\r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n", "calscale"},
		{"calscale-whitespace", "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nCALSCALE: GREGORIAN \r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n", "calscale"},
	}
	for _, c := range cases {
		r, ok := Parse([]byte(c.doc))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != c.why {
			t.Errorf("%s: events=%d refusals=%+v ok=%v, want %s", c.name, len(r.Events), r.Refusals, ok, c.why)
		}
	}

	for _, meta := range []string{
		"ATTACH;VALUE=BINARY:AAEC",
		"DESCRIPTION;VALUE=URI:https://example.com/description",
	} {
		r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\n" + meta + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("ungrammatical VALUE/ENCODING shape %s: events=%d refusals=%+v, want lexical", meta, len(r.Events), r.Refusals)
		}
	}
}

func TestMalformedStructureRefuses(t *testing.T) {
	version := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
	start := "DTSTART:20270618T100000Z\r\n"
	cases := []struct {
		name string
		doc  string
	}{
		{"missing-end-vcalendar", version + evt(start)},
		{"unclosed-vevent", version + "BEGIN:VEVENT\r\n" + start + "END:VCALENDAR\r\n"},
		{"parameterized-vevent-begin", version + "BEGIN;X-P=1:VEVENT\r\n" + start + "END:VEVENT\r\nEND:VCALENDAR\r\n"},
		{"parameterized-vevent-end", version + "BEGIN:VEVENT\r\n" + start + "END;X-P=1:VEVENT\r\nEND:VCALENDAR\r\n"},
		{"parameterized-vcalendar-begin", "BEGIN;X-P=1:VCALENDAR\r\nVERSION:2.0\r\n" + evt(start) + "END:VCALENDAR\r\n"},
		{"parameterized-vcalendar-end", version + evt(start) + "END;X-P=1:VCALENDAR\r\n"},
		{"suffixed-vevent-begin", version + "BEGIN:VEVENT;X=1\r\n" + start + "END:VEVENT\r\nEND:VCALENDAR\r\n"},
		{"suffixed-vevent-end", version + "BEGIN:VEVENT\r\n" + start + "END:VEVENT;X=1\r\nEND:VCALENDAR\r\n"},
		{"eof-inside-vevent", version + "BEGIN:VEVENT\r\n" + start},
		{"mismatched-nested-end", version + "BEGIN:VEVENT\r\n" + start + "BEGIN:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"},
		{"nested-vevent", version + "BEGIN:VEVENT\r\n" + start + "BEGIN:VEVENT\r\n" + start + "END:VEVENT\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"},
		{"direct-valarm", version + "BEGIN:VALARM\r\nEND:VALARM\r\n" + evt(start) + "END:VCALENDAR\r\n"},
		{"vtimezone-inside-vevent", version + "BEGIN:VEVENT\r\n" + start + "BEGIN:VTIMEZONE\r\nEND:VTIMEZONE\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"},
		{"unopened-end-in-calendar", version + "END:VEVENT\r\n" + evt(start) + "END:VCALENDAR\r\n"},
		{"unwrapped-vevent", "BEGIN:VEVENT\r\n" + start + "END:VEVENT\r\n"},
		{"unopened-end-before-calendar", "END:VEVENT\r\n" + cal(evt(start))},
		{"unopened-end-after-calendar", cal(evt(start)) + "END:VCALENDAR\r\n"},
		{"trailing-property", cal(evt(start)) + "X-WR-CALNAME:Home\r\n"},
		{"blank-line-in-calendar", version + "\r\n" + evt(start) + "END:VCALENDAR\r\n"},
	}
	for _, c := range cases {
		r, ok := Parse([]byte(c.doc))
		if !ok || r.Total == 0 || len(r.Events) != 0 || len(r.Refusals) != r.Total {
			t.Errorf("%s: r=%+v ok=%v, want structural refusals and no accepted events", c.name, r, ok)
			continue
		}
		for i, rf := range r.Refusals {
			if rf.Why != "structure" {
				t.Errorf("%s refusal %d = %q, want structure", c.name, i, rf.Why)
			}
		}
	}
}

func TestEmptyMalformedParametersRefuse(t *testing.T) {
	start := "DTSTART:20270618T100000Z\r\n"
	structural := []struct {
		name string
		doc  string
	}{
		{"empty-param-begin-vevent", "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN;:VEVENT\r\n" + start + "END:VEVENT\r\nEND:VCALENDAR\r\n"},
		{"empty-param-end-vevent", "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n" + start + "END;:VEVENT\r\nEND:VCALENDAR\r\n"},
		{"empty-param-begin-vcalendar", "BEGIN;:VCALENDAR\r\nVERSION:2.0\r\n" + evt(start) + "END:VCALENDAR\r\n"},
		{"empty-param-end-vcalendar", "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + evt(start) + "END;:VCALENDAR\r\n"},
		{"double-semi-begin-vevent", "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN;;X-P=1:VEVENT\r\n" + start + "END:VEVENT\r\nEND:VCALENDAR\r\n"},
	}
	for _, c := range structural {
		r, ok := Parse([]byte(c.doc))
		if !ok || r.Total != 1 || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "structure" {
			t.Errorf("%s: r=%+v ok=%v, want one structure refusal", c.name, r, ok)
		}
	}

	r, ok := Parse([]byte(cal(evt("DTSTART;:20270618T100000Z\r\n"))))
	if !ok || r.Total != 1 || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
		t.Errorf("empty-param-dtstart: r=%+v ok=%v, want one lexical refusal", r, ok)
	}
}

func TestPropertyValueTypeInventoryCoversPropertyCensus(t *testing.T) {
	for name := range rfc5545Properties {
		if _, ok := propertyValueTypes[name]; !ok {
			t.Errorf("property census name %s lacks a value-type lexical entry", name)
		}
	}
	if len(rfc5545Properties) != 46 {
		t.Fatalf("RFC 5545 property census size = %d, want 46", len(rfc5545Properties))
	}
	for _, ext := range []string{"X-VIRELAI-OFF", "X-VIRELAI-NEXT", "X-VIRELAI-HHMM"} {
		if _, ok := propertyValueTypes[ext]; !ok {
			t.Errorf("extension %s lacks a value-type lexical entry", ext)
		}
	}
}

func TestStrictCRLFLineLexer(t *testing.T) {
	valid := cal(evt("DTSTART:20270618T100000Z\r\nSUMMARY:line\r\n"))
	r, ok := Parse([]byte(valid))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("CRLF control: r=%+v ok=%v", r, ok)
	}

	cases := []struct {
		name string
		doc  string
	}{
		{"lf-only", strings.ReplaceAll(valid, "\r\n", "\n")},
		{"mixed-crlf-lf", strings.Replace(valid, "SUMMARY:line\r\n", "SUMMARY:line\n", 1)},
		{"lf-folded-dtstart", "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nDTSTART:20270618T1000\n 00Z\nEND:VEVENT\nEND:VCALENDAR\n"},
		{"extra-cr-before-crlf-on-dtstart", strings.Replace(valid, "DTSTART:20270618T100000Z\r\n", "DTSTART:20270618T100000Z\r\r\n", 1)},
		{"extra-cr-before-crlf-on-begin", strings.Replace(valid, "BEGIN:VEVENT\r\n", "BEGIN:VEVENT\r\r\n", 1)},
		{"final-line-cr-no-lf", strings.TrimSuffix(valid, "\r\n") + "\r"},
		{"final-line-no-break", strings.TrimSuffix(valid, "\r\n")},
	}
	for _, c := range cases {
		r, ok := Parse([]byte(c.doc))
		if !ok || r.Total != 1 || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%s: r=%+v ok=%v, want one lexical refusal", c.name, r, ok)
		}
	}
}

func TestRRULEOrdinalDigitArityIsExact(t *testing.T) {
	refused := []struct {
		name  string
		start string
		rule  string
	}{
		{"byday-pos001-overlong", "20270104T100000Z", "BYDAY=001MO"},
		{"byday-pos0001-overlong", "20270104T100000Z", "BYDAY=0001MO"},
		{"byday-plus001-overlong", "20270104T100000Z", "BYDAY=+001MO"},
		{"byday-neg001-overlong", "20270125T100000Z", "BYDAY=-001MO"},
		{"bymd-pos001-overlong", "20270101T100000Z", "BYMONTHDAY=001"},
		{"bymd-pos0001-overlong", "20270101T100000Z", "BYMONTHDAY=0001"},
		{"bymd-plus001-overlong", "20270101T100000Z", "BYMONTHDAY=+001"},
		{"bymd-neg001-overlong", "20270131T100000Z", "BYMONTHDAY=-001"},
	}
	for _, c := range refused {
		doc := cal(evt("DTSTART:" + c.start + "\r\nRRULE:FREQ=MONTHLY;" + c.rule + "\r\n"))
		r, ok := Parse([]byte(doc))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "rrule" {
			t.Errorf("%s: events=%d refusals=%+v ok=%v, want rrule refusal", c.name, len(r.Events), r.Refusals, ok)
		}
	}

	accepted := []struct {
		start string
		rule  string
	}{
		{"20270104T100000Z", "BYDAY=1MO"},
		{"20270104T100000Z", "BYDAY=01MO"},
		{"20270125T100000Z", "BYDAY=-1MO"},
		{"20270101T100000Z", "BYMONTHDAY=1"},
		{"20270101T100000Z", "BYMONTHDAY=01"},
		{"20270131T100000Z", "BYMONTHDAY=-1"},
	}
	for _, c := range accepted {
		doc := cal(evt("DTSTART:" + c.start + "\r\nRRULE:FREQ=MONTHLY;" + c.rule + "\r\n"))
		r, ok := Parse([]byte(doc))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("grammatical ordinal %s: r=%+v ok=%v, want accepted", c.rule, r, ok)
		}
	}
}

func TestPropertyNameCaseFoldingIsASCIIOnly(t *testing.T) {
	r, ok := Parse([]byte(cal(evt("dtstart:20270618T100000Z\r\nsummary:lower ascii\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 || r.Events[0].Summary != "lower ascii" {
		t.Fatalf("ASCII lowercase property names: r=%+v ok=%v", r, ok)
	}

	for _, line := range []string{
		"dtſtart:20270618T100000Z",
		"DTſTART:20270618T100000Z",
		"DTSTART;TZID=America/New_York;X-ſ=1:20270618T100000",
	} {
		r, ok := Parse([]byte(cal(evt(line + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%q: r=%+v ok=%v, want one lexical refusal", line, r, ok)
		}
	}
}

func TestContentLineByteAndFoldingLexicon(t *testing.T) {
	validFold := cal(evt("DTSTART:20270618T100000Z\r\nSUMMARY:one\r\n\ttwo three\r\n"))
	r, ok := Parse([]byte(validFold))
	if !ok || len(r.Events) != 1 || r.Events[0].Summary != "onetwo three" {
		t.Fatalf("HTAB fold: r=%+v ok=%v", r, ok)
	}

	utf8Fold := []byte("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nDTSTART:20270618T100000Z\r\nSUMMARY:caf")
	utf8Fold = append(utf8Fold, 0xc3)
	utf8Fold = append(utf8Fold, []byte("\r\n ")...)
	utf8Fold = append(utf8Fold, 0xa9)
	utf8Fold = append(utf8Fold, []byte("\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")...)
	r, ok = Parse(utf8Fold)
	if !ok || len(r.Events) != 1 || r.Events[0].Summary != "café" {
		t.Fatalf("UTF-8 split across a fold: r=%+v ok=%v", r, ok)
	}

	bad := []struct {
		name string
		doc  []byte
	}{
		{"orphan-fold", []byte(" folded\r\n" + cal(evt("DTSTART:20270618T100000Z\r\n")))},
		{"invalid-utf8", append([]byte("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nDTSTART:20270618T100000Z\r\nSUMMARY:bad"), 0xff, 0xfe, '\r', '\n', 'E', 'N', 'D', ':', 'V', 'E', 'V', 'E', 'N', 'T', '\r', '\n', 'E', 'N', 'D', ':', 'V', 'C', 'A', 'L', 'E', 'N', 'D', 'A', 'R', '\r', '\n')},
		{"control-in-value", []byte(cal(evt("DTSTART:20270618T100000Z\r\nSUMMARY:bad\x01value\r\n")))},
		{"del-in-value", []byte(cal(evt("DTSTART:20270618T100000Z\r\nSUMMARY:bad\x7fvalue\r\n")))},
		{"blank-line", []byte("BEGIN:VCALENDAR\r\n\r\nVERSION:2.0\r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n")},
	}
	for _, c := range bad {
		r, ok := Parse(c.doc)
		if !ok || len(r.Events) != 0 || len(r.Refusals) == 0 {
			t.Errorf("%s: r=%+v ok=%v, want lexical refusals", c.name, r, ok)
			continue
		}
		for _, rf := range r.Refusals {
			if rf.Why != "lexical" && rf.Why != "structure" {
				t.Errorf("%s: refusal=%s, want lexical/structure", c.name, rf.Why)
			}
		}
	}
}

func TestParameterLexicon(t *testing.T) {
	accepted := []string{
		"SUMMARY;X-P=\"a:b;c,d\":quoted delimiters",
		"SUMMARY;X-P=hé:nonascii parameter text",
		"SUMMARY;X-P=:empty paramtext is the RFC's *SAFE-CHAR production",
		"DTSTART;TZID=America/New_York;X-OTHER=1:20270618T100000",
	}
	for _, line := range accepted {
		body := line + "\r\n"
		if strings.HasPrefix(line, "DTSTART") {
			body = line + "\r\n"
		} else {
			body = "DTSTART:20270618T100000Z\r\n" + line + "\r\n"
		}
		r, ok := Parse([]byte(cal(evt(body))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("accepted parameter %q: r=%+v ok=%v", line, r, ok)
		}
	}

	refused := []string{
		"SUMMARY;X-P=\"unterminated:value",
		"SUMMARY;X-P=unquoted\"quote:value",
		"SUMMARY;X-ſ=1:value",
		"SUMMARY;=1:value",
		"SUMMARY;X-P:value",
	}
	for _, line := range refused {
		r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\n" + line + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("malformed parameter %q: r=%+v ok=%v, want lexical", line, r, ok)
		}
	}
}

func TestTextValueLexicon(t *testing.T) {
	r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\nSUMMARY:Unicode café and \\\\slash\\, comma\\; semi\\nnewline\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("valid TEXT escapes/non-ASCII: r=%+v ok=%v", r, ok)
	}
	for _, value := range []string{
		`trailing\`, `bad\qescape`, "raw,comma", "raw;semicolon",
	} {
		r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\nSUMMARY:" + value + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("TEXT %q: r=%+v ok=%v, want lexical", value, r, ok)
		}
	}
}

func TestCaseInsensitivityIsASCIIOnlyAcrossTokens(t *testing.T) {
	doc := "begin:vcalendar\r\nversion:2.0\r\nbegin:vevent\r\n" +
		"dtstart;value=date-time:20270618T100000Z\r\n" +
		"summary:ascii lower\r\nstatus:confirmed\r\n" +
		"rrule:freq=daily;count=0002\r\nend:vevent\r\nend:vcalendar\r\n"
	r, ok := Parse([]byte(doc))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("ASCII lowercase tokens: r=%+v ok=%v", r, ok)
	}

	for _, rule := range []string{
		"RRULE:ſreq=daily",
		"RRULE:FREQ=dſily",
		"RRULE:FREQ=DAILY;BYDAY=1ſO",
	} {
		r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\n" + rule + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "rrule" {
			t.Errorf("%s: r=%+v ok=%v, want rrule", rule, r, ok)
		}
	}
}

func TestListAndValueTypeTokenLexicon(t *testing.T) {
	// An escaped comma is data in the one TEXT item; only an unescaped comma
	// starts the next item. CATEGORIES is accept-skip metadata, but its list
	// shape is still validated before it may be ignored.
	r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\nCATEGORIES:one\\,two,three\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("escaped comma in TEXT list: r=%+v ok=%v", r, ok)
	}
	r, ok = Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\nSEQUENCE;VALUE=ſ:1\r\n"))))
	if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
		t.Fatalf("non-ASCII VALUE type token: r=%+v ok=%v, want lexical", r, ok)
	}

	// A malformed line inside an already-refused VEVENT must not widen into
	// an object-level refusal that erases an independent valid event.
	doc := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" +
		"BEGIN:VEVENT\r\nDTSTART:20270618T100000Z\r\nRRULE:BAD\r\nSUMMARY:x\nEND:VEVENT\r\n" +
		"BEGIN:VEVENT\r\nDTSTART:20270619T100000Z\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
	r, ok = Parse([]byte(doc))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 1 || r.Refusals[0].Why != "rrule" {
		t.Fatalf("event-scoped lexical damage: r=%+v ok=%v", r, ok)
	}
}

func TestNumericValueLexiconIsExhaustive(t *testing.T) {
	validRecurValues := []string{
		"FREQ=DAILY;COUNT=0002;INTERVAL=0001",
		"FREQ=SECONDLY;BYSECOND=0,00,60;BYMINUTE=0,59;BYHOUR=0,23",
		"FREQ=MONTHLY;BYDAY=1MO,01TU,-2FR;BYMONTHDAY=1,01,-31",
		"FREQ=YEARLY;BYYEARDAY=1,001,-366;BYWEEKNO=1,01,-53;BYMONTH=1,01,12;BYSETPOS=1,001,-366;WKST=SU",
	}
	for _, v := range validRecurValues {
		if !validRecur(v) {
			t.Errorf("validRecur(%q)=false, want true", v)
		}
	}
	invalidRecurValues := []string{
		"FREQ=DAILY;COUNT=", "FREQ=DAILY;INTERVAL=+1",
		"FREQ=SECONDLY;BYSECOND=001", "FREQ=SECONDLY;BYSECOND=61",
		"FREQ=MINUTELY;BYMINUTE=001", "FREQ=HOURLY;BYHOUR=001",
		"FREQ=MONTHLY;BYDAY=001MO", "FREQ=MONTHLY;BYMONTHDAY=001",
		"FREQ=YEARLY;BYYEARDAY=0001", "FREQ=YEARLY;BYWEEKNO=001",
		"FREQ=YEARLY;BYMONTH=001", "FREQ=YEARLY;BYSETPOS=0001",
		"FREQ=YEARLY;WKST=1MO", "FREQ=DAILY;FREQ=DAILY",
	}
	for _, v := range invalidRecurValues {
		if validRecur(v) {
			t.Errorf("validRecur(%q)=true, want false", v)
		}
	}

	for _, v := range []string{"+0100", "-0500", "+0000", "+013000", "-235959"} {
		if !validUTCOffset(v) {
			t.Errorf("validUTCOffset(%q)=false, want true", v)
		}
	}
	for _, v := range []string{"0100", "+010", "+01000", "+2400", "+0060", "+000060", "-0000", "-000000"} {
		if validUTCOffset(v) {
			t.Errorf("validUTCOffset(%q)=true, want false", v)
		}
	}

	for _, v := range []string{"P1W", "+P1D", "-PT15M", "P15DT5H0M20S", "PT5H30M", "PT1S", "P0001D"} {
		if !validDuration(v) {
			t.Errorf("validDuration(%q)=false, want true", v)
		}
	}
	for _, v := range []string{"P", "PT", "P1Y", "P1M", "PT1H3S", "PT1H3M4X", "P1WT1H", "P1DD"} {
		if validDuration(v) {
			t.Errorf("validDuration(%q)=true, want false", v)
		}
	}
	for _, v := range []string{"19970101T180000Z/19970102T070000Z", "19970101T180000Z/PT5H30M"} {
		if !validPeriod(v) {
			t.Errorf("validPeriod(%q)=false, want true", v)
		}
	}
	for _, v := range []string{"19970101T180000Z", "/PT5H", "19970101T180000Z/", "19970101T180000Z/P", "19970101T180000Z/-PT5H"} {
		if validPeriod(v) {
			t.Errorf("validPeriod(%q)=true, want false", v)
		}
	}
}

func TestNumericLexicalRefusalsReachDecoder(t *testing.T) {
	acceptedMetadata := []string{
		"SEQUENCE:0", "SEQUENCE:+0002", "PRIORITY:09", "GEO:37.386013;-122.082932",
		"REQUEST-STATUS:2.0;Success", "DTSTAMP:20261022T120000Z",
	}
	for _, meta := range acceptedMetadata {
		r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\n" + meta + "\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("valid numeric metadata %q: r=%+v ok=%v", meta, r, ok)
		}
	}

	refusedMetadata := []string{
		"SEQUENCE:x", "SEQUENCE:2147483648", "SEQUENCE:-1", "PRIORITY:10", "PRIORITY:010",
		"GEO:37.386013", "GEO:37,386013;-122.082932", "REQUEST-STATUS:2;Success",
		"REQUEST-STATUS:2.0.1.4;Success", "DTSTAMP:20261022T120000", "DTSTAMP:20261022T126000Z",
	}
	for _, meta := range refusedMetadata {
		r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\n" + meta + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("malformed numeric metadata %q: r=%+v ok=%v, want lexical", meta, r, ok)
		}
	}

	nested := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + evt("DTSTART:20270618T100000Z\r\n") +
		"BEGIN:VTIMEZONE\r\nTZID:America/New_York\r\nBEGIN:STANDARD\r\nDTSTART:19701101T020000\r\nTZOFFSETFROM:+010\r\nTZOFFSETTO:-0500\r\nEND:STANDARD\r\nEND:VTIMEZONE\r\nEND:VCALENDAR\r\n"
	r, ok := Parse([]byte(nested))
	if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
		t.Errorf("malformed VTIMEZONE UTC-OFFSET: r=%+v ok=%v, want lexical", r, ok)
	}

	freebusy := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + evt("DTSTART:20270618T100000Z\r\n") +
		"BEGIN:VFREEBUSY\r\nFREEBUSY:20270618T100000Z/P\r\nEND:VFREEBUSY\r\nEND:VCALENDAR\r\n"
	r, ok = Parse([]byte(freebusy))
	if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
		t.Errorf("malformed FREEBUSY PERIOD/DURATION: r=%+v ok=%v, want lexical", r, ok)
	}
}

func TestSkippedExtensionPropertyParameterGrammar(t *testing.T) {
	cases := []struct {
		line   string
		accept bool
	}{
		{"X-PROP;CN=Foo,Bar:value\r\n", false},
		{"X-PROP;ALTREP=cid:part@example:value\r\n", false},
		{"X-PROP;LANGUAGE=en---US:value\r\n", false},
		{"X-PROP;CN=Foo;CN=Bar:value\r\n", true},
		{"IANA-PROP;LANGUAGE=x-:value\r\n", false},
		{"X-PROP;CN=Foo;LANGUAGE=en-US;X-OTHER=1;X-OTHER=2:value\r\n", true},
		{"IANA-PROP;ALTREP=\"cid:part@example\";IANA-OTHER=a,b:value\r\n", true},
	}
	for _, tc := range cases {
		doc := cal("BEGIN:X-EMPTY\r\n" + tc.line + "END:X-EMPTY\r\n" + evt("DTSTART:20270618T100000Z\r\n"))
		r, ok := Parse([]byte(doc))
		if !ok || r.Total != 1 {
			t.Fatalf("%q: r=%+v ok=%v, want one counted event", tc.line, r, ok)
		}
		if tc.accept {
			if len(r.Events) != 1 || len(r.Refusals) != 0 {
				t.Errorf("%q: events=%d refusals=%+v, want accepted", tc.line, len(r.Events), r.Refusals)
			}
		} else if len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%q: events=%d refusals=%+v, want one lexical refusal", tc.line, len(r.Events), r.Refusals)
		}
	}
}

func TestCalendarStructureRelaxationsAreExplicitlyBehavioral(t *testing.T) {
	cases := map[string]string{
		"missing-prodid":    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n",
		"duplicate-prodid":  "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//one//EN\r\nPRODID:-//two//EN\r\n" + evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n",
		"empty-x-component": cal("BEGIN:X-EMPTY\r\nEND:X-EMPTY\r\n" + evt("DTSTART:20270618T100000Z\r\n")),
	}
	for name, doc := range cases {
		r, ok := Parse([]byte(doc))
		if !ok || r.Total != 1 || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("%s: r=%+v ok=%v, want one accepted event under the documented structural relaxation", name, r, ok)
		}
	}
}

func TestRFC5545ProductionInventoryIsCompleteAndAccounted(t *testing.T) {
	inv := rfc5545Inventory()
	if len(inv) != 252 {
		t.Fatalf("production inventory size=%d, want the mechanically extracted 252", len(inv))
	}
	seen := map[string]bool{}
	counts := map[productionDecision]int{}
	for _, ent := range inv {
		if ent.name == "" || ent.section == "" || ent.basis == "" {
			t.Errorf("incomplete inventory entry: %+v", ent)
		}
		if seen[ent.name] {
			t.Errorf("duplicate production %s", ent.name)
		}
		seen[ent.name] = true
		counts[ent.decision]++
	}
	for _, decision := range []productionDecision{productionEnforced, productionRefused, productionRelaxed} {
		if counts[decision] == 0 {
			t.Errorf("decision %d has no productions; classification is not honest", decision)
		}
	}
	for _, name := range []string{"calprops", "x-comp"} {
		if !seen[name] {
			t.Fatalf("inventory missing structural production %s", name)
		}
	}
	for _, ent := range inv {
		if (ent.name == "calprops" || ent.name == "x-comp") && ent.decision != productionRelaxed {
			t.Errorf("%s decision=%d, want deliberate bounded-model relaxation rather than a false enforcement claim", ent.name, ent.decision)
		}
	}
	if len(rfc5545CoherenceInventory) != 7 {
		t.Fatalf("coherence inventory size=%d, want closed set of 7", len(rfc5545CoherenceInventory))
	}
	for _, ent := range rfc5545CoherenceInventory {
		if ent.name == "" || ent.basis == "" {
			t.Errorf("incomplete coherence entry: %+v", ent)
		}
	}
}

func TestDSTGapExDateDoesNotMatchValidPostTransitionWall(t *testing.T) {
	doc := cal(evt(
		"DTSTART;TZID=America/New_York:20270307T030000\r\n" +
			"RRULE:FREQ=DAILY;COUNT=10\r\n" +
			"EXDATE;TZID=America/New_York:20270314T023000\r\n"))
	r, ok := Parse([]byte(doc))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	occ, trunc := Expand(r.Events[0], 0, wallOf(2027, 4, 1, 0, 0), clockfmt.UTC, 16)
	if trunc || len(occ) != 10 {
		t.Fatalf("occ=%+v len=%d trunc=%v, want all ten occurrences", occ, len(occ), trunc)
	}
	want := wallOf(2027, 3, 14, 3, 0)
	found := false
	for _, o := range occ {
		if o.Wall == want {
			found = true
		}
	}
	if !found {
		t.Fatalf("nonexistent EXDATE removed valid 2027-03-14 03:00 occurrence: %+v", occ)
	}
}

func TestNonexistentExDateDoesNotAliasTransitionInstant(t *testing.T) {
	doc := cal(evt(
		"DTSTART;TZID=America/New_York:20270307T030000\r\n" +
			"RRULE:FREQ=DAILY;COUNT=10\r\n" +
			"EXDATE;TZID=America/New_York:20270314T023000\r\n" +
			"EXDATE:20270314T070000Z\r\n"))
	r, ok := Parse([]byte(doc))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	if len(r.Events[0].ExDates) != 2 {
		t.Fatalf("EXDATE canonicalization aliased the gap wall onto the transition instant: %+v", r.Events[0].ExDates)
	}
}

func TestNonexistentFloatingExDateUsesTheParseZone(t *testing.T) {
	doc := cal(evt(
		"DTSTART:20270307T023000\r\n" +
			"RRULE:FREQ=DAILY;COUNT=4\r\n" +
			"EXDATE;TZID=America/New_York:20270314T023000\r\n" +
			"EXDATE:20270314T023000\r\n"))
	ny, okZone := clockfmt.Parse("America/New_York")
	if !okZone {
		t.Fatal("America/New_York missing from curated zones")
	}
	r, ok := ParseInZone([]byte(doc), ny)
	if !ok || len(r.Events) != 1 || len(r.Events[0].ExDates) != 1 {
		t.Fatalf("New York nonexistent floating alias: r=%+v ok=%v", r, ok)
	}
	r, ok = ParseInZone([]byte(doc), clockfmt.UTC)
	if !ok || len(r.Events) != 1 || len(r.Events[0].ExDates) != 2 {
		t.Fatalf("UTC distinct nonexistent floating exception: r=%+v ok=%v", r, ok)
	}
}

func TestDSTGapOccurrenceUsesPreGapOffset(t *testing.T) {
	ev := Event{Start: Stamp{Wall: wallOf(2027, 3, 12, 2, 30), TZID: "America/New_York"}, HasStart: true,
		Rule: Rule{Freq: FreqDaily}}
	occ, trunc := Expand(ev, 0, wallOf(2027, 3, 18, 0, 0), clockfmt.UTC, 16)
	if trunc {
		t.Fatalf("expansion truncated: %+v", occ)
	}
	gapWall := wallOf(2027, 3, 14, 2, 30)
	found := false
	for _, o := range occ {
		if o.Wall == gapWall {
			found = true
			if want := wallOf(2027, 3, 14, 7, 30); o.At != want {
				t.Fatalf("gap occurrence at=%d, want RFC pre-gap instant %d in %+v", o.At, want, occ)
			}
		}
	}
	if !found {
		t.Fatalf("RFC pre-gap recurrence wall missing from %+v", occ)
	}
	for _, want := range []int64{wallOf(2027, 3, 13, 2, 30), wallOf(2027, 3, 15, 2, 30)} {
		found := false
		for _, o := range occ {
			if o.Wall == want {
				found = true
			}
		}
		if !found {
			t.Fatalf("existing neighbor wall %d missing from %+v", want, occ)
		}
	}
}

func TestDSTGapCountCountsTheGapInterpretation(t *testing.T) {
	ev := Event{Start: Stamp{Wall: wallOf(2027, 3, 13, 2, 30), TZID: "America/New_York"}, HasStart: true,
		Rule: Rule{Freq: FreqDaily, Count: 3}}
	occ, trunc := Expand(ev, 0, wallOf(2027, 3, 20, 0, 0), clockfmt.UTC, 8)
	if trunc || len(occ) != 3 {
		t.Fatalf("occ=%+v trunc=%v", occ, trunc)
	}
	for i, want := range []int64{wallOf(2027, 3, 13, 2, 30), wallOf(2027, 3, 14, 2, 30), wallOf(2027, 3, 15, 2, 30)} {
		if occ[i].Wall != want {
			t.Fatalf("occurrence %d wall=%d, want %d in %+v", i, occ[i].Wall, want, occ)
		}
	}
	if want := wallOf(2027, 3, 14, 7, 30); occ[1].At != want {
		t.Fatalf("gap occurrence at=%d, want %d", occ[1].At, want)
	}
}

func TestDSTGapPreGapOffsetAcrossZones(t *testing.T) {
	cases := []struct {
		zone       string
		wall, want int64
	}{
		{"America/New_York", wallOf(2027, 3, 14, 2, 30), 1805009400},
		{"Europe/Berlin", wallOf(2027, 3, 28, 2, 30), 1806197400},
		{"Australia/Sydney", wallOf(2027, 10, 3, 2, 30), 1822494600},
		{"Australia/Lord_Howe", wallOf(2027, 10, 3, 2, 15), 1822491900},
		{"Pacific/Auckland", wallOf(2027, 9, 26, 2, 30), 1821882600},
		{"Africa/Cairo", wallOf(2027, 4, 30, 0, 30), 1809037800},
		{"America/Havana", wallOf(2027, 3, 14, 0, 30), 1805002200},
	}
	for _, c := range cases {
		z, ok := clockfmt.Parse(c.zone)
		if !ok {
			t.Fatalf("%s missing from curated zones", c.zone)
		}
		at, resolution := ResolveStamp(Stamp{Wall: c.wall, TZID: c.zone}, clockfmt.UTC)
		if resolution != clockfmt.WallNonexistent || at != c.want {
			t.Errorf("%s resolution=(at=%d,%v), want nonexistent pre-gap instant %d in zone %d", c.zone, at, resolution, c.want, z)
		}
	}
}

func TestDSTGapExDateCanonicalizesUTCPreGapAlias(t *testing.T) {
	doc := cal(evt(
		"DTSTART;TZID=America/New_York:20270313T023000\r\n" +
			"RRULE:FREQ=DAILY;COUNT=3\r\n" +
			"EXDATE;TZID=America/New_York:20270314T023000\r\n" +
			"EXDATE:20270314T073000Z\r\n"))
	r, ok := Parse([]byte(doc))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
	if len(r.Events[0].ExDates) != 1 {
		t.Fatalf("pre-gap EXDATE aliases canonicalized to %d entries, want one instant", len(r.Events[0].ExDates))
	}
	occ, trunc := Expand(r.Events[0], 0, wallOf(2027, 3, 20, 0, 0), clockfmt.UTC, 8)
	if trunc || len(occ) != 2 {
		t.Fatalf("occ=%+v trunc=%v", occ, trunc)
	}
	for i, want := range []int64{wallOf(2027, 3, 13, 2, 30), wallOf(2027, 3, 15, 2, 30)} {
		if occ[i].Wall != want {
			t.Fatalf("occurrence %d wall=%d, want %d in %+v", i, occ[i].Wall, want, occ)
		}
	}
}

func TestDSTAmbiguousWallUsesFirstInstantConsistently(t *testing.T) {
	ev := Event{Start: Stamp{Wall: wallOf(2027, 11, 6, 1, 30), TZID: "America/New_York"}, HasStart: true,
		Rule: Rule{Freq: FreqDaily}}
	occ, trunc := Expand(ev, wallOf(2027, 11, 6, 0, 0), wallOf(2027, 11, 9, 0, 0), clockfmt.UTC, 8)
	if trunc || len(occ) != 3 {
		t.Fatalf("occ=%+v trunc=%v", occ, trunc)
	}
	ambiguous := wallOf(2027, 11, 7, 1, 30)
	firstInstant := wallOf(2027, 11, 7, 5, 30)
	found := false
	for _, o := range occ {
		if o.Wall == ambiguous {
			found = true
			if o.At != firstInstant {
				t.Fatalf("ambiguous occurrence at=%d, want earliest instant %d", o.At, firstInstant)
			}
		}
	}
	if !found {
		t.Fatalf("ambiguous wall occurrence missing: %+v", occ)
	}
	ev.ExDates = []Stamp{{Wall: ambiguous, TZID: "America/New_York"}}
	occ, trunc = Expand(ev, wallOf(2027, 11, 6, 0, 0), wallOf(2027, 11, 9, 0, 0), clockfmt.UTC, 8)
	if trunc || len(occ) != 2 {
		t.Fatalf("ambiguous EXDATE occ=%+v trunc=%v", occ, trunc)
	}
	for _, o := range occ {
		if o.Wall == ambiguous {
			t.Fatalf("ambiguous EXDATE did not remove the matching first occurrence: %+v", occ)
		}
	}
	ev.ExDates = []Stamp{{Wall: wallOf(2027, 11, 7, 6, 30), UTC: true}}
	occ, trunc = Expand(ev, wallOf(2027, 11, 6, 0, 0), wallOf(2027, 11, 9, 0, 0), clockfmt.UTC, 8)
	if trunc || len(occ) != 3 {
		t.Fatalf("second-instant EXDATE occ=%+v trunc=%v", occ, trunc)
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

func TestSequentialWellFormedObjectsRemainIndependent(t *testing.T) {
	one := cal(evt("DTSTART:20270615T143000Z\r\nSUMMARY:one\r\n"))
	two := cal(evt("DTSTART:20270616T143000Z\r\nSUMMARY:two\r\n"))
	r, ok := Parse([]byte(one + two))
	if !ok || r.Total != 2 || len(r.Events) != 2 || len(r.Refusals) != 0 ||
		r.Events[0].Summary != "one" || r.Events[1].Summary != "two" {
		t.Fatalf("r=%+v ok=%v", r, ok)
	}
}

func TestIndependentComponentsSkipWhole(t *testing.T) {
	doc := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" +
		"BEGIN:VTIMEZONE\r\nTZID:America/New_York\r\n" +
		"BEGIN:STANDARD\r\nDTSTART:19701101T020000\r\nTZOFFSETFROM:-0400\r\nTZOFFSETTO:-0500\r\nEND:STANDARD\r\n" +
		"END:VTIMEZONE\r\n" +
		"BEGIN:VTODO\r\nUID:todo@example.com\r\nBEGIN:VALARM\r\nTRIGGER:-PT10M\r\nEND:VALARM\r\nEND:VTODO\r\n" +
		"BEGIN:X-EXPORTER-COMP\r\nX-NEUTRAL:value\r\nEND:X-EXPORTER-COMP\r\n" +
		evt("DTSTART:20270615T143000Z\r\nSUMMARY:component test\r\n") +
		"END:VCALENDAR\r\n"
	r, ok := Parse([]byte(doc))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 || r.Events[0].Summary != "component test" {
		t.Fatalf("r=%+v ok=%v", r, ok)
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
	if got, want := r.Events[0].Summary, "Dentist, 3rd floor; bring card\nnotes"; got != want {
		t.Fatalf("summary=%q want %q", got, want)
	}
}

func TestTextNewlineEscapeRoundTripsExactly(t *testing.T) {
	input := cal(evt("DTSTART:20270615T143000Z\r\nSUMMARY:first\\nsecond\r\n"))
	r, ok := Parse([]byte(input))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("parse r=%+v ok=%v", r, ok)
	}
	if got, want := r.Events[0].Summary, "first\nsecond"; got != want {
		t.Fatalf("decoded summary=%q want %q", got, want)
	}
	b, ok := Emit(r.Events)
	if !ok {
		t.Fatal("Emit refused a newline-bearing RFC TEXT summary")
	}
	if !strings.Contains(string(b), "SUMMARY:first\\nsecond\r\n") {
		t.Fatalf("re-emitted bytes %q do not preserve the escaped newline", b)
	}
	r2, ok := Parse(b)
	if !ok || len(r2.Events) != 1 || r2.Events[0].Summary != "first\nsecond" {
		t.Fatalf("re-parse r=%+v ok=%v", r2, ok)
	}
}

func TestDTENDCoherenceWithDTSTART(t *testing.T) {
	base := func(lines string) string { return cal(evt(lines)) }
	refused := []struct {
		name  string
		lines string
	}{
		{"dtend-before", "DTSTART:20270618T110000Z\r\nDTEND:20270618T100000Z\r\n"},
		{"dtend-equal", "DTSTART:20270618T100000Z\r\nDTEND:20270618T100000Z\r\n"},
		{"dtend-floating-start-utc-end", "DTSTART:20270618T100000\r\nDTEND:20270618T110000Z\r\n"},
		{"dtend-utc-start-floating-end", "DTSTART:20270618T100000Z\r\nDTEND:20270618T110000\r\n"},
		{"dtend-zoned-before-instant", "DTSTART:20270618T120000Z\r\nDTEND;TZID=America/New_York:20270618T070000\r\n"},
		{"dtend-date-equal", "DTSTART;VALUE=DATE:20270618\r\nDTEND;VALUE=DATE:20270618\r\n"},
	}
	for _, c := range refused {
		r, ok := Parse([]byte(base(c.lines)))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "dtend" {
			t.Errorf("%s: r=%+v ok=%v, want one dtend refusal", c.name, r, ok)
		}
	}
	accepted := []struct {
		name  string
		lines string
	}{
		{"utc-order", "DTSTART:20270618T100000Z\r\nDTEND:20270618T110000Z\r\n"},
		{"floating-order", "DTSTART:20270618T100000\r\nDTEND:20270618T110000\r\n"},
		{"zoned-order-across-spellings", "DTSTART:20270618T120000Z\r\nDTEND;TZID=America/New_York:20270618T080001\r\n"},
		{"date-order", "DTSTART;VALUE=DATE:20270618\r\nDTEND;VALUE=DATE:20270619\r\n"},
	}
	for _, c := range accepted {
		r, ok := Parse([]byte(base(c.lines)))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("%s: r=%+v ok=%v, want accepted", c.name, r, ok)
		}
	}
}

func TestRoundSevenValueLexiconRepair(t *testing.T) {
	// PRODID is calendar-level TEXT: malformed escapes and raw structured
	// delimiters are lexical damage even though the value itself is skipped.
	for name, prodid := range map[string]string{
		"prodid-bad-escape":    `PRODID:bad\qescape`,
		"prodid-raw-semicolon": "PRODID:raw;semicolon",
	} {
		doc := "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + prodid + "\r\n" +
			evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n"
		r, ok := Parse([]byte(doc))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%s: r=%+v ok=%v, want one lexical refusal", name, r, ok)
		}
	}

	// Structure semicolons split REQUEST-STATUS; escaped semicolons remain
	// TEXT data inside one field.
	r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\nREQUEST-STATUS:2.0;Success\\; retried\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("escaped REQUEST-STATUS semicolon: r=%+v ok=%v", r, ok)
	}

	// RFC 5545 binary = *(4b-char) [b-end], so empty is grammatical; the
	// required BASE64 encoding parameter is not optional.
	r, ok = Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\nATTACH;ENCODING=BASE64;VALUE=BINARY:\r\n"))))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("empty valid BINARY: r=%+v ok=%v", r, ok)
	}
	for _, line := range []string{
		"ATTACH;VALUE=BINARY:AAEC",
		"ATTACH;ENCODING=BASE64:AAEC",
		"ATTACH;VALUE=BINARY;ENCODING=BASE64:AAEC",
	} {
		r, ok = Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\n" + line + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%s: r=%+v ok=%v, want lexical", line, r, ok)
		}
	}
}

func TestPropertySpecificValueConstraints(t *testing.T) {
	withFreebusy := func(value string) string {
		return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + evt("DTSTART:20270618T100000Z\r\n") +
			"BEGIN:VFREEBUSY\r\nFREEBUSY:" + value + "\r\nEND:VFREEBUSY\r\nEND:VCALENDAR\r\n"
	}
	for name, value := range map[string]string{
		"freebusy-floating":    "20270618T100000/20270618T110000",
		"freebusy-mixed":       "20270618T100000Z/20270618T110000",
		"freebusy-reversed":    "20270618T110000Z/20270618T100000Z",
		"freebusy-equal":       "20270618T100000Z/20270618T100000Z",
		"freebusy-zero-length": "20270618T100000Z/PT0S",
		"freebusy-negative":    "20270618T100000Z/-PT1S",
	} {
		r, ok := Parse([]byte(withFreebusy(value)))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%s: r=%+v ok=%v, want lexical", name, r, ok)
		}
	}
	r, ok := Parse([]byte(withFreebusy("20270618T100000Z/20270618T110000Z,20270618T120000Z/PT30M")))
	if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
		t.Fatalf("valid UTC FREEBUSY periods: r=%+v ok=%v", r, ok)
	}

	for _, geo := range []string{"GEO:99.0;-122.0", "GEO:-91.0;-122.0", "GEO:37.0;-181.0", "GEO:37.0;180.1"} {
		r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\n" + geo + "\r\n"))))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%s: r=%+v ok=%v, want lexical", geo, r, ok)
		}
	}
	for _, geo := range []string{"GEO:90.0;180.0", "GEO:-90.0;-180.0", "GEO:+37.386013;-122.082932"} {
		r, ok := Parse([]byte(cal(evt("DTSTART:20270618T100000Z\r\n" + geo + "\r\n"))))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("%s: r=%+v ok=%v, want accepted", geo, r, ok)
		}
	}
}

func TestRecurCrossPartLexicalConstraints(t *testing.T) {
	for _, rule := range []string{
		"FREQ=DAILY;COUNT=2;UNTIL=20270620T000000Z",
		"FREQ=DAILY;UNTIL=20270620T000000Z;COUNT=2",
	} {
		if validRecur(rule) {
			t.Errorf("validRecur(%q)=true, want COUNT/UNTIL mutual exclusion", rule)
		}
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
		"negative-wall":   {Start: Stamp{Wall: -1, UTC: true}, HasStart: true},
		"far-year":        {Start: Stamp{Wall: 253402300800, UTC: true}, HasStart: true},
		"carriage-return": {Summary: "a\rb", Start: Stamp{Wall: 1}, HasStart: true},
		"control":         {Summary: "a\x01b", Start: Stamp{Wall: 1}, HasStart: true},
		"bad-end":         {Start: Stamp{Wall: 1}, HasStart: true, End: Stamp{Wall: -1}, HasEnd: true},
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
// curated TZID, a 48-byte summary that escapes to 96, DTEND, UNTIL (longer
// than COUNT), sixteen TZID EXDATEs, and all three store extension properties.
// The canonical recurrence-modifier ceiling is BYMONTHDAY: 12 bytes of
// `;BYMONTHDAY=` overhead plus a 31-byte payload beats monthly BYDAY's
// 7+34. The payload maximum is eight negative two-digit monthdays. DTSTART
// is January 21 so it synchronizes with -11 in a 31-day month.
// X-VIRELAI-NEXT uses the largest int64 cursor the extension
// accepts. Observed v2 cost: 1451 bytes for a one-event document, 1375
// incremental bytes per event, and 44076 bytes for the 32-event store bound.
func TestMeasuredCapacity(t *testing.T) {
	mask := uint64(0)
	for _, d := range []int{-10, -11, -12, -13, -14, -15, -16, -17} {
		mask |= monthDayBit(d)
	}
	tz := "America/Argentina/Buenos_Aires"
	st := Stamp{Wall: wallOf(2027, 1, 21, 9, 0), TZID: tz}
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
		NextAt: 9223372036854775807, HasNext: true,
		EditHHMM: 2359, HasEditHHMM: true,
	}
	one, ok := Emit([]Event{ev})
	if !ok {
		t.Fatal("capacity fixture must be inside the accepted subset")
	}
	parsed, parseOK := Parse(one)
	if !parseOK || len(parsed.Events) != 1 || len(parsed.Refusals) != 0 {
		t.Fatalf("capacity fixture does not re-enter the accepted subset: %+v ok=%v", parsed, parseOK)
	}
	evs := make([]Event, MaxEvents)
	for i := range evs {
		evs[i] = ev
	}
	full, ok := Emit(evs)
	if !ok {
		t.Fatal("capacity fixture at MaxEvents must emit")
	}
	if len(one) != 1451 || len(full) != 44076 {
		t.Fatalf("measured capacity one=%d full=%d, want 1451/44076", len(one), len(full))
	}
	if per := (len(full) - len(one)) / (MaxEvents - 1); per != 1375 {
		t.Fatalf("incremental bytes/event=%d, want 1375", per)
	}
}
