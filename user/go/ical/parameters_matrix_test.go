package ical

import (
	"strings"
	"testing"
)

// parameters_matrix_test.go is the rerunnable property/parameter grammar
// oracle. The admitted sets below are written from the RFC 5545 property
// productions, not scraped from the implementation: every defined standard
// parameter is crossed with every property at one behavioral surface where
// the bounded decoder can accept that property. X/iana other-params are
// separate probes because those productions may repeat.
//
// Parameter admission is a property-production function, not a component-
// specific function: RFC 5545 attaches the parameter grammar to the property
// and the decoder applies the same centralized registry inside skipped
// components. The matrix therefore uses one accepting surface per property
// rather than redundantly multiplying properties across every skipped
// component in which they are grammatical. Properties semantically refused in
// VEVENT but grammatical in skipped components use matrixSkipped. The only
// registry-only row may be one with no accepting bounded surface at all
// (currently METHOD, always an iTIP object refusal); that invariant is pinned
// by TestMatrixBehavioralScopeRuleIsComplete.

type matrixScope uint8

const (
	matrixCalendar matrixScope = 1 << iota
	matrixEvent
	matrixAlarm
	matrixSkipped
	matrixRegistryOnly
)

type parameterMatrixEntry struct {
	name     string
	value    string
	scopes   matrixScope
	admitted []string
}

func matrixParams(names ...string) []string { return names }

var parameterMatrix = []parameterMatrixEntry{
	// Calendar object properties (RFC 5545 §3.7).
	{"CALSCALE", "GREGORIAN", matrixCalendar, matrixParams()},
	{"METHOD", "REQUEST", matrixRegistryOnly, matrixParams()},
	{"PRODID", "-//t//EN", matrixCalendar, matrixParams()},
	{"VERSION", "2.0", matrixCalendar, matrixParams()},

	// VEVENT properties (RFC 5545 §3.6.1). ATTACH, ATTENDEE, DESCRIPTION,
	// and SUMMARY are also grammatical in VALARM.
	{"ATTACH", "https://example.com/agenda.pdf", matrixEvent | matrixAlarm, matrixParams("FMTTYPE", "ENCODING", "VALUE")},
	{"ATTENDEE", "mailto:person@example.com", matrixEvent | matrixAlarm, matrixParams("CUTYPE", "MEMBER", "ROLE", "PARTSTAT", "RSVP", "DELEGATED-TO", "DELEGATED-FROM", "SENT-BY", "CN", "DIR", "LANGUAGE")},
	{"CATEGORIES", "One,Two", matrixEvent, matrixParams("LANGUAGE")},
	{"CLASS", "PUBLIC", matrixEvent, matrixParams()},
	{"COMMENT", "a comment", matrixEvent, matrixParams("ALTREP", "LANGUAGE")},
	{"CONTACT", "a contact", matrixEvent, matrixParams("ALTREP", "LANGUAGE")},
	{"CREATED", "20270618T090000Z", matrixEvent, matrixParams()},
	{"DESCRIPTION", "a description", matrixEvent | matrixAlarm, matrixParams("ALTREP", "LANGUAGE")},
	{"DTSTAMP", "20270618T090000Z", matrixEvent, matrixParams()},
	{"DTSTART", "20270618T100000Z", matrixEvent, matrixParams("VALUE", "TZID")},
	{"DTEND", "20270618T110000Z", matrixEvent, matrixParams("VALUE", "TZID")},
	{"DURATION", "PT15M", matrixAlarm, matrixParams()},
	{"EXDATE", "20270618T100000Z", matrixEvent, matrixParams("VALUE", "TZID")},
	{"GEO", "37.386013;-122.082932", matrixEvent, matrixParams()},
	{"LAST-MODIFIED", "20270618T090000Z", matrixEvent, matrixParams()},
	{"LOCATION", "a location", matrixEvent, matrixParams("ALTREP", "LANGUAGE")},
	{"ORGANIZER", "mailto:owner@example.com", matrixEvent, matrixParams("CN", "DIR", "SENT-BY", "LANGUAGE")},
	{"PRIORITY", "0", matrixEvent, matrixParams()},
	{"RDATE", "20270619T100000Z", matrixSkipped, matrixParams("VALUE", "TZID")},
	{"RECURRENCE-ID", "20270618T100000Z", matrixSkipped, matrixParams("VALUE", "TZID", "RANGE")},
	{"RELATED-TO", "parent@example.com", matrixEvent, matrixParams("RELTYPE")},
	{"REQUEST-STATUS", "2.0;Success", matrixEvent, matrixParams("LANGUAGE")},
	{"RESOURCES", "One,Two", matrixEvent, matrixParams("ALTREP", "LANGUAGE")},
	{"RRULE", "FREQ=DAILY", matrixEvent, matrixParams()},
	{"SEQUENCE", "0", matrixEvent, matrixParams()},
	{"STATUS", "CONFIRMED", matrixEvent, matrixParams()},
	{"SUMMARY", "a summary", matrixEvent | matrixAlarm, matrixParams("ALTREP", "LANGUAGE")},
	{"TRANSP", "OPAQUE", matrixEvent, matrixParams()},
	{"UID", "uid@example.com", matrixEvent, matrixParams()},
	{"URL", "https://example.com/event", matrixEvent, matrixParams()},

	// Standard properties grammatical outside VEVENT. ACTION, TRIGGER,
	// DURATION, and REPEAT are behaviorally probed through VALARM; the VTODO,
	// VFREEBUSY, and VTIMEZONE surfaces are probed through skipped components so
	// malformed standard parameters cannot normalize there either.
	{"PERCENT-COMPLETE", "0", matrixSkipped, matrixParams()},
	{"COMPLETED", "20270618T100000Z", matrixSkipped, matrixParams()},
	{"DUE", "20270618T100000Z", matrixSkipped, matrixParams("VALUE", "TZID")},
	{"FREEBUSY", "20270618T100000Z/20270618T110000Z", matrixSkipped, matrixParams("FBTYPE")},
	{"TZID", "America/New_York", matrixSkipped, matrixParams()},
	{"TZNAME", "EST", matrixSkipped, matrixParams("LANGUAGE")},
	{"TZOFFSETFROM", "-0400", matrixSkipped, matrixParams()},
	{"TZOFFSETTO", "-0500", matrixSkipped, matrixParams()},
	{"TZURL", "https://example.com/tz", matrixSkipped, matrixParams()},
	{"ACTION", "EMAIL", matrixAlarm, matrixParams()},
	{"REPEAT", "1", matrixAlarm, matrixParams()},
	{"TRIGGER", "-PT15M", matrixAlarm, matrixParams("VALUE", "RELATED")},

	// Recognized extension properties. EXRULE follows RRULE's legacy
	// parameter shape. The X-VIRELAI properties are store-owned interpreted
	// extensions whose bounded contract admits only repeat x/iana other-param:
	// unlike opaque x-prop bytes, their VALUE/ENCODING spellings would change
	// interpreted store state and are deliberately outside the extension grammar.
	{"EXRULE", "FREQ=DAILY", matrixSkipped, matrixParams()},
	{"X-VIRELAI-OFF", "TRUE", matrixEvent, matrixParams()},
	{"X-VIRELAI-NEXT", "1", matrixEvent, matrixParams()},
	{"X-VIRELAI-HHMM", "930", matrixEvent, matrixParams()},
}

type standardParameterProbe struct {
	name  string
	value string
}

var standardParameterProbes = []standardParameterProbe{
	{"ALTREP", `"cid:part1@example.org"`},
	{"CN", "Foo"},
	{"CUTYPE", "INDIVIDUAL"},
	{"DELEGATED-FROM", `"mailto:delegator@example.com"`},
	{"DELEGATED-TO", `"mailto:delegate@example.com"`},
	{"DIR", `"ldap://example.com/dc=example"`},
	{"ENCODING", "BASE64"},
	{"FMTTYPE", "text/plain"},
	{"FBTYPE", "BUSY"},
	{"LANGUAGE", "en-US"},
	{"MEMBER", `"mailto:group@example.com"`},
	{"PARTSTAT", "ACCEPTED"},
	{"RANGE", "THISANDFUTURE"},
	{"RELATED", "END"},
	{"RELTYPE", "PARENT"},
	{"ROLE", "CHAIR"},
	{"RSVP", "TRUE"},
	{"SENT-BY", `"mailto:assistant@example.com"`},
	{"TZID", "America/New_York"},
	{"VALUE", "DATE-TIME"},
}

func matrixHasParameter(entry parameterMatrixEntry, name string) bool {
	for _, admitted := range entry.admitted {
		if admitted == name {
			return true
		}
	}
	return false
}

// matrixLine renders one otherwise-valid property line carrying paramText.
// ATTACH's inline-binary branch, TRIGGER's absolute/relative split, and
// TZID's exclusion of UTC/DATE values are production-level parameter
// combinations, so the fixture adjusts positive probes instead of pretending
// each parameter is independent there. Negative TZID coherence probes are in
// TestSkippedTZIDValueCoherence.
func matrixLine(entry parameterMatrixEntry, paramText string) string {
	value := entry.value
	if strings.Contains(paramText, "TZID=") && (matrixHasParameter(entry, "TZID")) {
		value = strings.TrimSuffix(value, "Z")
	}
	if entry.name == "TRIGGER" && strings.Contains(paramText, "VALUE=DATE-TIME") {
		value = "20270618T100000Z"
	}
	if entry.name == "ATTACH" && (strings.Contains(paramText, "ENCODING=BASE64") || strings.Contains(paramText, "VALUE=DATE-TIME")) {
		paramText = strings.Replace(paramText, "VALUE=DATE-TIME", "VALUE=BINARY", 1)
		if !strings.Contains(paramText, "ENCODING=BASE64") {
			paramText = "ENCODING=BASE64;" + paramText
		}
		if !strings.Contains(paramText, "VALUE=BINARY") {
			paramText += ";VALUE=BINARY"
		}
		value = "AAEC"
	}
	return entry.name + ";" + paramText + ":" + value + "\r\n"
}

func matrixProbeLine(entry parameterMatrixEntry, probe standardParameterProbe, duplicate bool) string {
	paramText := probe.name + "=" + probe.value
	if duplicate {
		paramText += ";" + probe.name + "=" + probe.value
	}
	return matrixLine(entry, paramText)
}

func matrixOtherParamLine(entry parameterMatrixEntry) string {
	return matrixLine(entry, "X-OTHER=1;X-OTHER=2;IANA-THING=a,b")
}

func matrixEventDocument(entry parameterMatrixEntry, line string) string {
	body := "DTSTART:20270618T100000Z\r\n" + line
	if entry.name == "DTSTART" {
		body = line
	}
	return cal(evt(body))
}

func matrixAlarmDocument(entry parameterMatrixEntry, line string) string {
	var alarm strings.Builder
	if entry.name != "ACTION" {
		alarm.WriteString("ACTION:EMAIL\r\n")
	}
	if entry.name != "TRIGGER" {
		alarm.WriteString("TRIGGER:-PT15M\r\n")
	}
	if entry.name != "SUMMARY" {
		alarm.WriteString("SUMMARY:alarm subject\r\n")
	}
	if entry.name != "DESCRIPTION" {
		alarm.WriteString("DESCRIPTION:alarm body\r\n")
	}
	if entry.name != "ATTENDEE" {
		alarm.WriteString("ATTENDEE:mailto:person@example.com\r\n")
	}
	if entry.name == "DURATION" {
		alarm.WriteString("REPEAT:1\r\n")
	}
	if entry.name == "REPEAT" {
		alarm.WriteString("DURATION:PT15M\r\n")
	}
	alarm.WriteString(line)
	return cal(evt("DTSTART:20270618T100000Z\r\nBEGIN:VALARM\r\n" + alarm.String() + "END:VALARM\r\n"))
}

func matrixSkippedDocument(entry parameterMatrixEntry, line string) string {
	var component string
	switch entry.name {
	case "PERCENT-COMPLETE", "COMPLETED", "DUE", "RDATE", "RECURRENCE-ID", "EXRULE":
		component = "BEGIN:VTODO\r\n" + line + "END:VTODO\r\n"
	case "FREEBUSY":
		component = "BEGIN:VFREEBUSY\r\n" + line + "END:VFREEBUSY\r\n"
	case "TZID", "TZURL":
		component = "BEGIN:VTIMEZONE\r\n" + line + "END:VTIMEZONE\r\n"
	case "TZNAME", "TZOFFSETFROM", "TZOFFSETTO":
		component = "BEGIN:VTIMEZONE\r\nBEGIN:STANDARD\r\n" + line + "END:STANDARD\r\nEND:VTIMEZONE\r\n"
	default:
		panic("no skipped-component matrix scope for " + entry.name)
	}
	return cal(evt("DTSTART:20270618T100000Z\r\n") + component)
}

func matrixCalendarDocument(entry parameterMatrixEntry, line string) string {
	version := "VERSION:2.0\r\n"
	prodid := "PRODID:-//t//EN\r\n"
	extra := ""
	switch entry.name {
	case "VERSION":
		version = line
	case "PRODID":
		prodid = line
	case "CALSCALE":
		extra = line
	}
	return "BEGIN:VCALENDAR\r\n" + version + prodid + extra +
		evt("DTSTART:20270618T100000Z\r\n") + "END:VCALENDAR\r\n"
}

func matrixEventRefusal(entry parameterMatrixEntry) string {
	switch entry.name {
	case "DTSTART", "DTEND", "EXDATE", "RRULE", "STATUS":
		return strings.ToLower(entry.name)
	case "X-VIRELAI-OFF", "X-VIRELAI-NEXT", "X-VIRELAI-HHMM":
		return "x-virelai"
	}
	return "property"
}

func matrixValueLexiconRefusal(entry parameterMatrixEntry) bool {
	switch entry.name {
	case "DTSTART", "DTEND", "EXDATE", "RRULE", "STATUS", "SUMMARY", "X-VIRELAI-OFF", "X-VIRELAI-NEXT", "X-VIRELAI-HHMM":
		return false
	}
	return true
}

func matrixCheck(t *testing.T, entry parameterMatrixEntry, scope matrixScope, line string, accept bool, context string) {
	t.Helper()
	var r Result
	var ok bool
	wantWhy := ""
	switch scope {
	case matrixCalendar:
		r, ok = Parse([]byte(matrixCalendarDocument(entry, line)))
		wantWhy = strings.ToLower(entry.name)
	case matrixEvent:
		r, ok = Parse([]byte(matrixEventDocument(entry, line)))
		wantWhy = matrixEventRefusal(entry)
		// VALUE/ENCODING select or re-encode the property value itself. On
		// accept-skip metadata those spellings have always been value-lexicon
		// refusals; keep that established name while newer admission failures
		// such as CN/LANGUAGE use the generic property refusal.
		if !accept && matrixValueLexiconRefusal(entry) && (strings.HasPrefix(context, "ENCODING") || strings.HasPrefix(context, "VALUE") || strings.HasPrefix(context, "malformed language") || context == "quoted language tag") {
			wantWhy = "lexical"
		}
	case matrixAlarm:
		r, ok = Parse([]byte(matrixAlarmDocument(entry, line)))
		wantWhy = "lexical"
	case matrixSkipped:
		r, ok = Parse([]byte(matrixSkippedDocument(entry, line)))
		wantWhy = "lexical"
	default:
		t.Fatalf("no behavioral matrix scope for %s", entry.name)
	}
	if !ok || r.Total != 1 {
		t.Fatalf("%s %s: r=%+v ok=%v, want one counted event", entry.name, context, r, ok)
	}
	if accept {
		if len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("%s %s: events=%d refusals=%+v, want accepted", entry.name, context, len(r.Events), r.Refusals)
		}
		return
	}
	if len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != wantWhy {
		t.Errorf("%s %s: events=%d refusals=%+v, want one %s refusal", entry.name, context, len(r.Events), r.Refusals, wantWhy)
	}
}

func matrixScopeName(scope matrixScope) string {
	switch scope {
	case matrixCalendar:
		return "calendar"
	case matrixEvent:
		return "event"
	case matrixAlarm:
		return "alarm"
	case matrixSkipped:
		return "skipped"
	}
	return "registry"
}

func TestParameterGrammarValueDependentCombinations(t *testing.T) {
	trigger := parameterMatrixEntry{name: "TRIGGER", value: "-PT15M"}
	matrixCheck(t, trigger, matrixAlarm, "TRIGGER;VALUE=DURATION;RELATED=END:-PT15M\r\n", true, "relative explicit-duration trigger")
	matrixCheck(t, trigger, matrixAlarm, "TRIGGER;VALUE=DATE-TIME;RELATED=END:20270618T100000Z\r\n", false, "absolute trigger with RELATED")

	attach := parameterMatrixEntry{name: "ATTACH", value: "https://example.com/agenda.pdf"}
	matrixCheck(t, attach, matrixEvent, "ATTACH;FMTTYPE=text/plain;ENCODING=BASE64;VALUE=BINARY:AAEC\r\n", true, "inline binary attach parameter sequence")
	r, ok := Parse([]byte(matrixEventDocument(attach, "ATTACH;ENCODING=BASE64;FMTTYPE=text/plain;VALUE=BINARY:AAEC\r\n")))
	if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
		t.Errorf("non-contiguous inline binary parameters: events=%d refusals=%+v ok=%v, want one lexical refusal", len(r.Events), r.Refusals, ok)
	}
}

func TestParameterGrammarRegistryMatchesMatrixOracle(t *testing.T) {
	if len(parameterMatrix) != 50 {
		t.Fatalf("parameter matrix has %d entries, want 46 RFC properties + EXRULE + three X-VIRELAI properties", len(parameterMatrix))
	}
	if len(propertyParameterGrammars) != len(parameterMatrix) {
		t.Fatalf("parameter registry has %d properties, matrix oracle has %d", len(propertyParameterGrammars), len(parameterMatrix))
	}
	seen := map[string]bool{}
	for _, entry := range parameterMatrix {
		if seen[entry.name] {
			t.Errorf("duplicate matrix property %s", entry.name)
		}
		seen[entry.name] = true
		grammar, ok := propertyParameterGrammars[entry.name]
		if !ok {
			t.Errorf("matrix property %s missing from parameter registry", entry.name)
			continue
		}
		if !grammar.repeatOther {
			t.Errorf("%s: repeatOther=false, but every bounded property production in the matrix admits repeat other-param", entry.name)
		}
		if len(grammar.standard) != len(entry.admitted) {
			t.Errorf("%s: registry admits %v, matrix oracle admits %v", entry.name, grammar.standard, entry.admitted)
			continue
		}
		for _, name := range entry.admitted {
			rule, ok := grammar.standard[name]
			if !ok {
				t.Errorf("%s: matrix-admitted standard parameter %s missing from registry", entry.name, name)
				continue
			}
			if rule.maxOccurrences != 1 {
				t.Errorf("%s;%s maxOccurrences=%d, want singleton cardinality", entry.name, name, rule.maxOccurrences)
			}
		}
	}
	for name := range propertyParameterGrammars {
		if !seen[name] {
			t.Errorf("registry property %s missing from matrix oracle", name)
		}
	}
	if len(standardParameterRules) != len(standardParameterProbes) {
		t.Fatalf("standard parameter rule count=%d, probe census count=%d", len(standardParameterRules), len(standardParameterProbes))
	}
	for _, probe := range standardParameterProbes {
		if !definedStandardParameter(probe.name) {
			t.Errorf("probe parameter %s missing from RFC standard census", probe.name)
		}
	}
}

func TestPropertyParameterMatrix(t *testing.T) {
	for _, entry := range parameterMatrix {
		for _, scope := range []matrixScope{matrixCalendar, matrixEvent, matrixAlarm, matrixSkipped} {
			if entry.scopes&scope == 0 {
				continue
			}
			t.Run(matrixScopeName(scope)+"/"+entry.name, func(t *testing.T) {
				for _, probe := range standardParameterProbes {
					admitted := matrixHasParameter(entry, probe.name)
					for _, duplicate := range []bool{false, true} {
						line := matrixProbeLine(entry, probe, duplicate)
						context := probe.name
						if duplicate {
							context += " duplicate"
						}
						matrixCheck(t, entry, scope, line, admitted && !duplicate, context)
					}
				}
				matrixCheck(t, entry, scope, matrixOtherParamLine(entry), true, "repeat x/iana other-param")
			})
		}
	}
}

func TestLanguageParameterRequiresRFC5646Wellformedness(t *testing.T) {
	summary := parameterMatrixEntry{name: "SUMMARY", value: "a summary"}
	valid := []string{
		"en", "en-US", "zh-Hant-CN", "x-private", "en-x-private",
		"es-419", "sl-rozaj-biske", "de-CH-1901", "i-klingon", "en-GB-oed",
		"zh-min-nan", "en-a-myext-b-other", "zh-cmn-Hans-CN", "en-abc",
		"de-CH-x-phonebk", "en-a-aaa",
	}
	for _, tag := range valid {
		matrixCheck(t, summary, matrixEvent, "SUMMARY;LANGUAGE="+tag+":a summary\r\n", true, "valid language "+tag)
	}
	invalid := []string{
		"-", "en---US", "123", "x-", "en-", "-en", "en--US",
		"en-abcdefghi", "en-x", "en-a", "en-a-", "en--x-private",
		"x", "i-notregistered", "en-1", "en-abc-def-ghi-jkl",
	}
	for _, tag := range invalid {
		matrixCheck(t, summary, matrixEvent, "SUMMARY;LANGUAGE="+tag+":a summary\r\n", false, "malformed language "+tag)
	}
}

func TestMatrixBehavioralScopeRuleIsComplete(t *testing.T) {
	behavioral := matrixCalendar | matrixEvent | matrixAlarm | matrixSkipped
	for _, entry := range parameterMatrix {
		if entry.name == "METHOD" {
			if entry.scopes != matrixRegistryOnly {
				t.Errorf("METHOD scopes=%d, want registry-only because every METHOD is an object-level iTIP refusal with no accepting bounded surface", entry.scopes)
			}
			continue
		}
		if entry.scopes&behavioral == 0 {
			t.Errorf("%s has no behavioral matrix surface; registry-only rows are limited to properties with no accepting bounded surface", entry.name)
		}
	}
}

func TestSkippedComponentMatrixScopeRule(t *testing.T) {
	// Parameter admission is a property-production function in both RFC 5545
	// and this decoder: the same grammar applies wherever the property is
	// grammatical. The exhaustive matrix therefore instantiates each property
	// once at one accepting surface instead of redundantly multiplying it by
	// every skipped component. These overlap probes pin that the skipped
	// parser really uses the same property grammar rather than a component-
	// specific subset.
	cases := []struct {
		name      string
		component string
		line      string
		accept    bool
	}{
		{"vtodo summary malformed language", "VTODO", "SUMMARY;LANGUAGE=x-:task\r\n", false},
		{"vtodo summary repeat other-param", "VTODO", "SUMMARY;X-OTHER=1;X-OTHER=2:task\r\n", true},
		{"standard rrule disallowed cn", "STANDARD", "RRULE;CN=Foo:FREQ=YEARLY\r\n", false},
		{"standard rdate repeat other-param", "STANDARD", "RDATE;X-OTHER=1;X-OTHER=2:20270618T100000Z\r\n", true},
	}
	for _, tc := range cases {
		var component string
		if tc.component == "STANDARD" {
			component = "BEGIN:VTIMEZONE\r\nBEGIN:STANDARD\r\n" + tc.line + "END:STANDARD\r\nEND:VTIMEZONE\r\n"
		} else {
			component = "BEGIN:" + tc.component + "\r\n" + tc.line + "END:" + tc.component + "\r\n"
		}
		doc := cal(evt("DTSTART:20270618T100000Z\r\n") + component)
		r, ok := Parse([]byte(doc))
		if !ok || r.Total != 1 {
			t.Fatalf("%s: r=%+v ok=%v, want one counted event", tc.name, r, ok)
		}
		if tc.accept {
			if len(r.Events) != 1 || len(r.Refusals) != 0 {
				t.Errorf("%s: events=%d refusals=%+v, want accepted", tc.name, len(r.Events), r.Refusals)
			}
		} else if len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%s: events=%d refusals=%+v, want one lexical refusal", tc.name, len(r.Events), r.Refusals)
		}
	}
}

func TestSkippedTZIDValueCoherence(t *testing.T) {
	cases := []struct {
		name      string
		component string
		line      string
		accept    bool
	}{
		{"vtodo rdate utc", "VTODO", "RDATE;TZID=America/New_York:20270619T100000Z\r\n", false},
		{"vtodo rdate date", "VTODO", "RDATE;VALUE=DATE;TZID=America/New_York:20270619\r\n", false},
		{"vtodo recurrence utc", "VTODO", "RECURRENCE-ID;TZID=America/New_York:20270618T100000Z\r\n", false},
		{"vtodo recurrence date", "VTODO", "RECURRENCE-ID;VALUE=DATE;TZID=America/New_York:20270618\r\n", false},
		{"vtodo due utc", "VTODO", "DUE;TZID=America/New_York:20270618T100000Z\r\n", false},
		{"vtodo due date", "VTODO", "DUE;VALUE=DATE;TZID=America/New_York:20270618\r\n", false},
		{"vtodo dtstart utc", "VTODO", "DTSTART;TZID=America/New_York:20270618T100000Z\r\n", false},
		{"vtodo exdate utc", "VTODO", "EXDATE;TZID=America/New_York:20270619T100000Z\r\n", false},
		{"vfreebusy dtend date", "VFREEBUSY", "DTEND;VALUE=DATE;TZID=America/New_York:20270619\r\n", false},
		{"standard exdate date", "STANDARD", "EXDATE;VALUE=DATE;TZID=America/New_York:20270619\r\n", false},
		{"vtodo rdate explicit datetime utc", "VTODO", "RDATE;VALUE=DATE-TIME;TZID=America/New_York:20270619T100000Z\r\n", false},
		{"vtodo rdate mixed list utc", "VTODO", "RDATE;TZID=America/New_York:20270619T100000,20270620T100000Z\r\n", false},
		{"vtodo rdate floating", "VTODO", "RDATE;TZID=America/New_York:20270619T100000\r\n", true},
		{"vtodo rdate floating list", "VTODO", "RDATE;TZID=America/New_York:20270619T100000,20270620T100000\r\n", true},
		{"vtodo rdate floating period", "VTODO", "RDATE;VALUE=PERIOD;TZID=America/New_York:20270619T100000/20270619T110000\r\n", true},
		{"vtodo recurrence floating", "VTODO", "RECURRENCE-ID;TZID=America/New_York:20270618T100000\r\n", true},
		{"vtodo due floating", "VTODO", "DUE;TZID=America/New_York:20270618T100000\r\n", true},
	}
	for _, tc := range cases {
		var component string
		if tc.component == "STANDARD" {
			component = "BEGIN:VTIMEZONE\r\nBEGIN:STANDARD\r\n" + tc.line + "END:STANDARD\r\nEND:VTIMEZONE\r\n"
		} else {
			component = "BEGIN:" + tc.component + "\r\n" + tc.line + "END:" + tc.component + "\r\n"
		}
		doc := cal(evt("DTSTART:20270618T100000Z\r\n") + component)
		r, ok := Parse([]byte(doc))
		if !ok || r.Total != 1 {
			t.Fatalf("%s: r=%+v ok=%v, want one counted event", tc.name, r, ok)
		}
		if tc.accept {
			if len(r.Events) != 1 || len(r.Refusals) != 0 {
				t.Errorf("%s: events=%d refusals=%+v, want accepted", tc.name, len(r.Events), r.Refusals)
			}
		} else if len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("%s: events=%d refusals=%+v, want one lexical refusal", tc.name, len(r.Events), r.Refusals)
		}
	}
}

func TestSkippedExtensionPropertyParameterCensus(t *testing.T) {
	entry := parameterMatrixEntry{name: "X-PROP", value: "value"}
	for _, probe := range standardParameterProbes {
		line := matrixLine(entry, probe.name+"="+probe.value)
		doc := cal("BEGIN:X-EMPTY\r\n" + line + "END:X-EMPTY\r\n" + evt("DTSTART:20270618T100000Z\r\n"))
		r, ok := Parse([]byte(doc))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("extension parameter %s: events=%d refusals=%+v ok=%v, want one accepted event", probe.name, len(r.Events), r.Refusals, ok)
		}

		repeated := matrixLine(entry, probe.name+"="+probe.value+";"+probe.name+"="+probe.value)
		doc = cal("BEGIN:X-EMPTY\r\n" + repeated + "END:X-EMPTY\r\n" + evt("DTSTART:20270618T100000Z\r\n"))
		r, ok = Parse([]byte(doc))
		if !ok || len(r.Events) != 1 || len(r.Refusals) != 0 {
			t.Errorf("repeated extension parameter %s: events=%d refusals=%+v ok=%v, want accepted under the generic *( parameter ) production", probe.name, len(r.Events), r.Refusals, ok)
		}
	}
}

func TestSkippedExtensionPropertyMalformedStandardParameters(t *testing.T) {
	cases := []string{
		"ALTREP=cid:part@example",
		"ALTREP=\"cid:a\",\"cid:b\"",
		"CN=Foo,Bar",
		"CUTYPE=\"INDIVIDUAL\"",
		"DELEGATED-FROM=mailto:a@example.com",
		"DELEGATED-TO=mailto:a@example.com",
		"DIR=ldap://example.com/dc=example",
		"ENCODING=7BIT",
		"FMTTYPE=text",
		"FBTYPE=\"BUSY\"",
		"LANGUAGE=en---US",
		"LANGUAGE=\"en-US\"",
		"MEMBER=mailto:group@example.com",
		"PARTSTAT=\"ACCEPTED\"",
		"RANGE=THISANDPAST",
		"RELATED=MIDDLE",
		"RELTYPE=\"PARENT\"",
		"ROLE=\"CHAIR\"",
		"RSVP=MAYBE",
		"SENT-BY=mailto:assistant@example.com",
		"TZID=\"America/New_York\"",
		"VALUE=\"DATE-TIME\"",
	}
	entry := parameterMatrixEntry{name: "X-PROP", value: "value"}
	for _, paramText := range cases {
		line := matrixLine(entry, paramText)
		doc := cal("BEGIN:X-EMPTY\r\n" + line + "END:X-EMPTY\r\n" + evt("DTSTART:20270618T100000Z\r\n"))
		r, ok := Parse([]byte(doc))
		if !ok || len(r.Events) != 0 || len(r.Refusals) != 1 || r.Refusals[0].Why != "lexical" {
			t.Errorf("malformed extension parameter %s: events=%d refusals=%+v ok=%v, want one lexical refusal", paramText, len(r.Events), r.Refusals, ok)
		}
	}
}

func TestMalformedLanguageRefusesAcrossAdmittingMatrixSurfaces(t *testing.T) {
	for _, entry := range parameterMatrix {
		if !matrixHasParameter(entry, "LANGUAGE") {
			continue
		}
		for _, scope := range []matrixScope{matrixCalendar, matrixEvent, matrixAlarm, matrixSkipped} {
			if entry.scopes&scope == 0 {
				continue
			}
			for _, tag := range []string{"-", "en---US", "123", "x-"} {
				line := matrixLine(entry, "LANGUAGE="+tag)
				matrixCheck(t, entry, scope, line, false, "malformed language "+tag)
			}
			matrixCheck(t, entry, scope, matrixLine(entry, `LANGUAGE="en-US"`), false, "quoted language tag")
		}
	}
}

func TestCalendarParameterCounterexamplesRefuse(t *testing.T) {
	cases := []struct {
		line string
		why  string
	}{
		{"VERSION;CN=Foo:2.0\r\n", "version"},
		{"VERSION;LANGUAGE=en:2.0\r\n", "version"},
		{"CALSCALE;CN=Foo:GREGORIAN\r\n", "calscale"},
		{"PRODID;CN=Foo:-//x//EN\r\n", "prodid"},
	}
	for _, c := range cases {
		var entry parameterMatrixEntry
		if strings.HasPrefix(c.line, "CALSCALE") {
			entry = parameterMatrixEntry{name: "CALSCALE", value: "GREGORIAN"}
		} else if strings.HasPrefix(c.line, "PRODID") {
			entry = parameterMatrixEntry{name: "PRODID", value: "-//x//EN"}
		} else {
			entry = parameterMatrixEntry{name: "VERSION", value: "2.0"}
		}
		if strings.ToLower(entry.name) != c.why {
			t.Fatalf("test fixture mismatch: %s refusal %s", entry.name, c.why)
		}
		matrixCheck(t, entry, matrixCalendar, c.line, false, "review counterexample")
	}
}
