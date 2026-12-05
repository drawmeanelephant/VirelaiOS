// Package ical is the bounded VCALENDAR model used by GOCLOCK. v2
// (M227c #4120) reads and writes the calendar shapes the store honours:
// timed floating/UTC/TZID stamps, all-day dates, DAILY/WEEKLY/MONTHLY
// recurrence with the bounded BYDAY/BYMONTHDAY/COUNT/UNTIL subset, and
// EXDATE. Shapes outside the subset are complete-event refusals with a
// named why. The input dialect is strict RFC 5545 CRLF content lines;
// malformed bytes/line endings/tokens are the lexical refusal, and malformed
// component structure is the structural refusal rather than a dropped or
// normalized block. Structure is strict at the boundary it
// corrupts: a malformed object refuses that object's events, and component
// structure outside any object refuses the stream. Exporter noise such as
// UID, DTSTAMP, ATTENDEE, VALARM and VTIMEZONE is skipped by shape, never
// half-parsed.
//
// Stamps carry Wall: the civil reading expressed as if UTC. Wall only
// becomes an epoch through a zone — UTC for a Z stamp, the named zone for
// TZID, or the caller's local zone for floating and all-day values.
package ical

import (
	"strings"
	"unicode/utf8"

	"virelai/clockfmt"
)

// The store bounds. MaxEvents is the whole-calendar bound; the recurrence
// bounds keep one event's rule and exception list finite, and
// MaxWindowOccurrences caps expansion independently of the view width.
const (
	MaxEvents            = 32
	MaxExDates           = 16
	MaxRuleValues        = 8
	MaxRuleCount         = 512
	MaxWindowOccurrences = 64
)

// Stamp is one parsed date or date-time. Wall is the civil fields read as
// UTC seconds. UTC reports the trailing Z; TZID is a curated clockfmt zone
// name; Date is an all-day date at civil midnight. Floating is the zero
// triple (UTC false, no TZID, Date false).
type Stamp struct {
	Wall int64
	UTC  bool
	TZID string
	Date bool
}

// Frequency is the recurrence frequency the bounded subset accepts.
type Frequency int

const (
	FreqNone Frequency = iota
	FreqDaily
	FreqWeekly
	FreqMonthly
)

// Rule is the bounded RRULE model. WeekdayMask bits are POSIX weekdays
// (Sunday bit 0); WeekdayOrd holds a monthly ordinal per weekday (zero
// means every occurrence of that weekday). MonthDayMask carries positive
// days in bits 0..30 and negative days in bits 31..61. Count and Until are
// mutually exclusive.
type Rule struct {
	Freq         Frequency
	WeekdayMask  uint8
	WeekdayOrd   [7]int8
	MonthDayMask uint64
	Count        int
	Until        Stamp
	HasUntil     bool
}

// Event is one honoured VEVENT. Off and NextAt/HasNext are Virelai's
// extension properties (X-VIRELAI-OFF and X-VIRELAI-NEXT): they are not
// calendar recurrence semantics, but they are the alarm store's arm state
// and next-fire cursor and therefore round-trip with the event.
type Event struct {
	Summary     string
	Start       Stamp
	HasStart    bool
	End         Stamp
	HasEnd      bool
	Rule        Rule
	ExDates     []Stamp
	Off         bool
	NextAt      int64
	HasNext     bool
	EditHHMM    int
	HasEditHHMM bool
}

// Refusal names one VEVENT the bounded decoder could not honour.
type Refusal struct {
	Why string
}

// Result is the whole parse: Total is every VEVENT seen, Events the
// honoured prefix of at most MaxEvents, and Refusals the named skips.
type Result struct {
	Events   []Event
	Refusals []Refusal
	Total    int
}

// calendarObject is one VCALENDAR object while it is being decoded. Its
// events are buffered because calendar properties are unordered: a METHOD
// after the last VEVENT still changes what every event in the object means.
type calendarObject struct {
	open         bool
	total        int
	events       []Event
	refusals     []Refusal
	why          string
	structure    bool
	lexical      bool
	versionSeen  bool
	calscaleSeen bool
}

// parseCalendarProperty classifies one direct child of VCALENDAR. VERSION
// must be exactly 2.0 and CALSCALE, when present, exactly GREGORIAN; METHOD
// is always a refusal because iTIP scheduling semantics are outside this
// store. PRODID is occurrence-neutral exporter identity. Every other direct
// property — including unknown calendar-level extensions — is ambiguous at
// object scope and refuses the object's events as calendar-property.
func (obj *calendarObject) parseCalendarProperty(name string, params []parameter, value string) {
	if obj.why != "" {
		return
	}
	spec, known := rfc5545Properties[name]
	if !known || !spec.calendar {
		obj.why = "calendar-property"
		return
	}
	switch name {
	case "METHOD":
		obj.why = "method"
	case "VERSION":
		if obj.versionSeen || hasValueParameter(params) || hasEncodingParameter(params) || value != "2.0" {
			obj.why = "version"
		}
		obj.versionSeen = true
	case "CALSCALE":
		if obj.calscaleSeen || hasValueParameter(params) || hasEncodingParameter(params) || !asciiEqualFold(value, "GREGORIAN") {
			obj.why = "calscale"
		}
		obj.calscaleSeen = true
	case "PRODID":
		// Product identity is metadata and duplicates do not change how the
		// bounded event properties are interpreted, but the TEXT value still
		// must be lexical before it may be skipped.
		if !validPropertyValueLexically(name, params, value) {
			obj.why = "lexical"
		}
	}
}

// refusalWhy is the object-level refusal, if any. VERSION is the one
// required calendar property whose absence changes the interpretation
// problem itself: without it the bytes may be a different calendar version,
// so the bounded decoder refuses rather than guessing RFC 5545.
func (obj *calendarObject) refusalWhy() string {
	if obj.structure {
		return "structure"
	}
	if obj.lexical {
		return "lexical"
	}
	if obj.why != "" {
		return obj.why
	}
	if !obj.versionSeen {
		return "version"
	}
	return ""
}

// flush appends the buffered object to r. An object-level refusal means no
// event in that object can be imported as snapshot semantics, so every
// processed event becomes the same named refusal; events past MaxEvents
// remain truncation, exactly as event-level refusals do.
func (r *Result) flush(obj *calendarObject) {
	if !obj.open {
		return
	}
	room := MaxEvents - len(r.Events) - len(r.Refusals)
	if why := obj.refusalWhy(); why != "" {
		n := obj.total
		if n > room {
			n = room
		}
		obj.events = nil
		obj.refusals = make([]Refusal, n)
		for i := range obj.refusals {
			obj.refusals[i].Why = why
		}
	}
	for _, ev := range obj.events {
		if room == 0 {
			break
		}
		r.Events = append(r.Events, ev)
		room--
	}
	for _, rf := range obj.refusals {
		if room == 0 {
			break
		}
		r.Refusals = append(r.Refusals, rf)
		room--
	}
	r.Total += obj.total
	*obj = calendarObject{}
}

func processedCount(r *Result, obj *calendarObject) int {
	return len(r.Events) + len(r.Refusals) + len(obj.events) + len(obj.refusals)
}

// misplacedComponent is the component-placement half of structure: VEVENT
// and the independent non-event components are direct VCALENDAR children,
// VALARM belongs inside VEVENT/VTODO, STANDARD/DAYLIGHT inside VTIMEZONE,
// and leaf components do not nest. Unknown X components are top-level
// extensions; inside another component their neutrality cannot be proven.
func misplacedComponent(component string, stack []string) bool {
	if len(stack) == 0 {
		switch component {
		case "VEVENT", "VTODO", "VJOURNAL", "VFREEBUSY", "VTIMEZONE":
			return false
		}
		return !strings.HasPrefix(component, "X-")
	}
	top := stack[len(stack)-1]
	switch top {
	case "VEVENT", "VTODO":
		return component != "VALARM"
	case "VTIMEZONE":
		return component != "STANDARD" && component != "DAYLIGHT"
	default:
		return true
	}
}

// Parse decodes b as a VCALENDAR with UTC as the reference zone for
// floating-time identity. ok=false means the bytes are not a vcalendar at
// all (no VEVENT inside); individual unsupported events are refusals,
// never partial events.
func Parse(b []byte) (Result, bool) {
	return ParseInZone(b, clockfmt.UTC)
}

// ParseInZone is Parse with the caller's local zone as the floating-time
// reference. Floating DATE-TIME values have no instant of their own; this
// decoder resolves them exactly where expansion does, so EXDATE identity,
// import identity and occurrence exclusion share one temporal domain.
func ParseInZone(b []byte, local clockfmt.Zone) (Result, bool) {
	var r Result
	var obj calendarObject
	inCal := false
	var stack []string
	var orphanStack []string
	streamStructure := false
	streamLexical := false
	var cur *Event
	var curSeen map[string]bool

	resetObject := func() {
		obj = calendarObject{}
		stack = nil
		cur = nil
		curSeen = nil
	}
	appendStreamRefusal := func() {
		if len(r.Events)+len(r.Refusals) < MaxEvents {
			r.Refusals = append(r.Refusals, Refusal{Why: "structure"})
		}
	}
	closeEvent := func() {
		if cur == nil {
			return
		}
		if !cur.HasStart {
			obj.refusals = append(obj.refusals, Refusal{Why: "dtstart"})
		} else if why := validateEvent(cur); why != "" {
			obj.refusals = append(obj.refusals, Refusal{Why: why})
		} else {
			cur.ExDates = canonicalizeExDates(cur.ExDates, local)
			obj.events = append(obj.events, *cur)
		}
		cur = nil
		curSeen = nil
	}

	refuseCurrent := func(why string) {
		if cur == nil {
			return
		}
		obj.refusals = append(obj.refusals, Refusal{Why: why})
		cur = nil
		curSeen = nil
	}
	markLexical := func() {
		if !inCal {
			streamLexical = true
			return
		}
		if len(stack) > 0 && stack[0] == "VEVENT" {
			if cur != nil {
				refuseCurrent("lexical")
			}
			return
		}
		obj.lexical = true
	}

	for _, input := range lines(b) {
		cl := prop(input.text)
		if input.bad || !cl.valid {
			markLexical()
		}
		name, params, value := cl.name, cl.params, cl.value
		switch name {
		case "BEGIN":
			component, exact := delimiterComponent(cl.paramsPresent, value)
			if !exact {
				if inCal {
					obj.structure = true
				} else {
					streamStructure = true
				}
				if component == "" {
					continue
				}
			}
			if component == "" {
				if inCal {
					obj.structure = true
				} else {
					streamStructure = true
				}
				continue
			}
			if !inCal {
				if len(orphanStack) == 0 && component == "VCALENDAR" {
					inCal = true
					obj = calendarObject{open: true}
					stack = nil
					cur = nil
					curSeen = nil
					continue
				}
				streamStructure = true
				if component == "VEVENT" {
					r.Total++
					appendStreamRefusal()
				}
				orphanStack = append(orphanStack, component)
				continue
			}
			if component == "VCALENDAR" {
				obj.structure = true
				stack = append(stack, component)
				continue
			}
			if misplacedComponent(component, stack) {
				obj.structure = true
			}
			if component == "VEVENT" && len(stack) == 0 {
				obj.total++
				if processedCount(&r, &obj) < MaxEvents {
					cur = &Event{}
					curSeen = make(map[string]bool)
				}
			}
			stack = append(stack, component)
		case "END":
			component, exact := delimiterComponent(cl.paramsPresent, value)
			if !exact {
				if inCal {
					obj.structure = true
				} else {
					streamStructure = true
				}
				if component == "" {
					continue
				}
			}
			if component == "" {
				if inCal {
					obj.structure = true
				} else {
					streamStructure = true
				}
				continue
			}
			if !inCal {
				streamStructure = true
				if len(orphanStack) == 0 {
					continue
				}
				top := orphanStack[len(orphanStack)-1]
				if component == top {
					orphanStack = orphanStack[:len(orphanStack)-1]
					continue
				}
				matched := -1
				for i := len(orphanStack) - 1; i >= 0; i-- {
					if orphanStack[i] == component {
						matched = i
						break
					}
				}
				if matched >= 0 {
					orphanStack = orphanStack[:matched]
				}
				continue
			}
			if component == "VCALENDAR" {
				if len(stack) != 0 {
					obj.structure = true
				}
				r.flush(&obj)
				inCal = false
				resetObject()
				continue
			}
			if len(stack) == 0 {
				obj.structure = true
				continue
			}
			top := stack[len(stack)-1]
			if component != top {
				obj.structure = true
				matched := -1
				for i := len(stack) - 1; i >= 0; i-- {
					if stack[i] == component {
						matched = i
						break
					}
				}
				if matched >= 0 {
					stack = stack[:matched]
					if component == "VEVENT" && len(stack) == 0 {
						cur = nil
						curSeen = nil
					}
				}
				continue
			}
			stack = stack[:len(stack)-1]
			if component == "VEVENT" && len(stack) == 0 {
				closeEvent()
			}
		default:
			if !inCal {
				streamStructure = true
				continue
			}
			if name == "" {
				obj.structure = true
				continue
			}
			if len(stack) == 0 {
				obj.parseCalendarProperty(name, params, value)
				continue
			}
			if len(stack) == 1 && stack[0] == "VEVENT" && cur != nil {
				if why := parseProp(cur, name, params, value, curSeen); why != "" {
					obj.refusals = append(obj.refusals, Refusal{Why: why})
					cur = nil
					curSeen = nil
				}
				continue
			}
			if !validPropertyValueLexically(name, params, value) {
				if len(stack) > 0 && stack[0] == "VEVENT" {
					if cur != nil {
						refuseCurrent("lexical")
					}
				} else {
					obj.lexical = true
				}
			}
		}
	}
	if inCal {
		obj.structure = true
		r.flush(&obj)
	}
	if len(orphanStack) != 0 {
		streamStructure = true
	}
	if streamStructure || streamLexical {
		why := "lexical"
		if streamStructure {
			why = "structure"
		}
		n := len(r.Events) + len(r.Refusals)
		r.Events = nil
		r.Refusals = make([]Refusal, n)
		for i := range r.Refusals {
			r.Refusals[i].Why = why
		}
	}
	return r, r.Total > 0
}

// parseProp folds one VEVENT property into ev; a non-empty result is the
// refusal name. The census in classification.go is authoritative: preserved
// properties are parsed here, occurrence-neutral metadata returns success
// without entering the model, semantic shapes outside the bounded subset
// name their refusal, and anything the census does not know refuses rather
// than being dropped silently.
func parseProp(ev *Event, name string, params []parameter, value string, seen map[string]bool) string {
	duplicate := func() bool {
		if seen[name] {
			return true
		}
		seen[name] = true
		return false
	}
	switch name {
	case "DTSTART":
		if ev.HasStart {
			return "dtstart"
		}
		st, why := stamp(params, value)
		if why != "" {
			return stampRefusal(why, "dtstart")
		}
		ev.Start, ev.HasStart = st, true
	case "DTEND":
		if ev.HasEnd {
			return "dtend"
		}
		st, why := stamp(params, value)
		if why != "" {
			return stampRefusal(why, "dtend")
		}
		ev.End, ev.HasEnd = st, true
	case "SUMMARY":
		if duplicate() || !admitSummaryParameters(params) {
			return "property"
		}
		if !validText(value, false) {
			return "lexical"
		}
		ev.Summary = unescape(value)
	case "RRULE":
		if ev.Rule.Freq != FreqNone || !admitOnlyOtherParameters(params) {
			return "rrule"
		}
		ru, ok := parseRule(value)
		if !ok {
			return "rrule"
		}
		ev.Rule = ru
	case "EXDATE":
		xs, ok := parseExDates(params, value)
		if !ok || len(ev.ExDates)+len(xs) > MaxExDates {
			return "exdate"
		}
		ev.ExDates = append(ev.ExDates, xs...)
	case "STATUS":
		if !admitOnlyOtherParameters(params) {
			return "status"
		}
		switch asciiUpper(value) {
		case "TENTATIVE", "CONFIRMED":
			// Non-cancelling status is descriptive: the occurrence set is unchanged.
		default:
			return "status"
		}
	case "X-VIRELAI-OFF":
		if duplicate() || hasValueParameter(params) || hasEncodingParameter(params) {
			return "x-virelai"
		}
		switch asciiUpper(value) {
		case "TRUE":
			ev.Off = true
		case "FALSE":
			ev.Off = false
		default:
			return "x-virelai"
		}
	case "X-VIRELAI-NEXT":
		if duplicate() || hasValueParameter(params) || hasEncodingParameter(params) {
			return "x-virelai"
		}
		n, ok := parseUint(value)
		if !ok {
			return "x-virelai"
		}
		ev.NextAt, ev.HasNext = int64(n), true
	case "X-VIRELAI-HHMM":
		if duplicate() || hasValueParameter(params) || hasEncodingParameter(params) {
			return "x-virelai"
		}
		n, ok := parseUint(value)
		if !ok || n > 2359 {
			return "x-virelai"
		}
		ev.EditHHMM, ev.HasEditHHMM = int(n), true
	default:
		if strings.HasPrefix(name, "X-VIRELAI-") {
			return "x-virelai"
		}
		spec, ok := classifyProperty(name)
		if !ok || !spec.event {
			return "property"
		}
		if !validPropertyValueLexically(name, params, value) {
			return "lexical"
		}
		switch spec.disposition {
		case propertyAcceptSkip:
			return ""
		case propertyRefuse:
			if spec.refusal != "" {
				return spec.refusal
			}
		}
		return "property"
	}
	return ""
}

// validateEvent is the cross-property half of the total decoder: the rule
// must belong to the bounded subset and be synchronized with DTSTART, the
// temporal value types must agree, and every exception must fit the bound.
func validateEvent(ev *Event) string {
	if !validStamp(ev.Start) {
		return "dtstart"
	}
	if ev.HasEnd {
		if !validStamp(ev.End) || ev.End.Date != ev.Start.Date {
			return "dtend"
		}
		if ev.End.Date {
			if ev.End.Wall <= ev.Start.Wall {
				return "dtend"
			}
		} else {
			startFloating := !ev.Start.UTC && ev.Start.TZID == ""
			endFloating := !ev.End.UTC && ev.End.TZID == ""
			if startFloating != endFloating {
				return "dtend"
			}
			if startFloating {
				if ev.End.Wall <= ev.Start.Wall {
					return "dtend"
				}
			} else {
				startAt, _ := ResolveStamp(ev.Start, clockfmt.UTC)
				endAt, _ := ResolveStamp(ev.End, clockfmt.UTC)
				if endAt <= startAt {
					return "dtend"
				}
			}
		}
	}
	if len(ev.ExDates) > MaxExDates {
		return "exdate"
	}
	for _, x := range ev.ExDates {
		if !validStamp(x) || x.Date != ev.Start.Date {
			return "exdate"
		}
	}
	if ev.Rule.Freq != FreqNone {
		if !validRule(ev.Rule) || !ruleSynchronized(ev) {
			return "rrule"
		}
		if ev.Rule.HasUntil {
			u := ev.Rule.Until
			if !validStamp(u) || u.Date != ev.Start.Date {
				return "rrule"
			}
			if !ev.Start.Date {
				startFloating := !ev.Start.UTC && ev.Start.TZID == ""
				if startFloating {
					if u.UTC || u.TZID != "" {
						return "rrule"
					}
				} else if !u.UTC {
					return "rrule"
				}
			}
		}
	}
	if ev.NextAt < 0 || ev.EditHHMM < 0 || ev.EditHHMM/100 > 23 || ev.EditHHMM%100 > 59 {
		return "x-virelai"
	}
	return ""
}

// validStamp rejects internal combinations the textual grammar cannot
// represent honestly.
func validStamp(st Stamp) bool {
	if st.Wall < 0 || (st.UTC && st.TZID != "") || (st.Date && (st.UTC || st.TZID != "")) {
		return false
	}
	if st.Date && st.Wall%86400 != 0 {
		return false
	}
	if st.TZID != "" && !validTZID(st.TZID) {
		return false
	}
	y, _, _ := civilFromDays(st.Wall / 86400)
	return y >= 0 && y <= 9999
}

// validRule checks the subset invariants independent of DTSTART.
func validRule(r Rule) bool {
	if r.Freq < FreqDaily || r.Freq > FreqMonthly {
		return false
	}
	if r.Count < 0 || r.Count > MaxRuleCount || (r.Count > 0 && r.HasUntil) {
		return false
	}
	bits := 0
	for w := 0; w < 7; w++ {
		if r.WeekdayMask&(1<<w) != 0 {
			bits++
		}
	}
	if bits > MaxRuleValues || monthDayCount(r.MonthDayMask) > MaxRuleValues {
		return false
	}
	switch r.Freq {
	case FreqDaily:
		return r.WeekdayMask == 0 && r.MonthDayMask == 0
	case FreqWeekly:
		if r.MonthDayMask != 0 {
			return false
		}
		for w := 0; w < 7; w++ {
			if r.WeekdayOrd[w] != 0 {
				return false
			}
		}
		return true
	case FreqMonthly:
		return r.WeekdayMask == 0 || r.MonthDayMask == 0
	}
	return false
}

// parseRule decodes the bounded RECUR grammar. INTERVAL=1 is accepted and
// normalized away; INTERVAL above 1 and every unlisted part is outside the
// subset.
func parseRule(value string) (Rule, bool) {
	if !validRecur(value) {
		return Rule{}, false
	}
	var r Rule
	seen := map[string]bool{}
	for _, part := range strings.Split(value, ";") {
		k, v, ok := strings.Cut(part, "=")
		if !ok || k == "" || v == "" || seen[asciiUpper(k)] {
			return Rule{}, false
		}
		k = asciiUpper(k)
		seen[k] = true
		switch k {
		case "FREQ":
			switch asciiUpper(v) {
			case "DAILY":
				r.Freq = FreqDaily
			case "WEEKLY":
				r.Freq = FreqWeekly
			case "MONTHLY":
				r.Freq = FreqMonthly
			default:
				return Rule{}, false
			}
		case "INTERVAL":
			n, ok := parseUint(v)
			if !ok || n != 1 {
				return Rule{}, false
			}
		case "COUNT":
			n, ok := parseUint(v)
			if !ok || n == 0 || n > MaxRuleCount {
				return Rule{}, false
			}
			r.Count = int(n)
		case "UNTIL":
			st, why := recurStamp(v)
			if why != "" {
				return Rule{}, false
			}
			r.Until, r.HasUntil = st, true
		case "BYDAY":
			if !parseByDay(v, &r) {
				return Rule{}, false
			}
		case "BYMONTHDAY":
			if !parseMonthDays(v, &r) {
				return Rule{}, false
			}
		default:
			return Rule{}, false
		}
	}
	if r.Freq == FreqNone {
		return Rule{}, false
	}
	return r, true
}

var weekdayNames = [7]string{"SU", "MO", "TU", "WE", "TH", "FR", "SA"}

// parseByDay accepts SU..SA with an optional monthly ordinal prefix. A
// weekday may occur once; duplicates are outside the bounded grammar.
func parseByDay(v string, r *Rule) bool {
	for _, tok := range strings.Split(v, ",") {
		if len(tok) < 2 {
			return false
		}
		daypart := tok[len(tok)-2:]
		w := -1
		for i, n := range weekdayNames {
			if asciiEqualFold(daypart, n) {
				w = i
			}
		}
		if w < 0 || r.WeekdayMask&(1<<w) != 0 {
			return false
		}
		ord := 0
		prefix := tok[:len(tok)-2]
		if prefix != "" {
			sign := 1
			if prefix[0] == '+' {
				prefix = prefix[1:]
			} else if prefix[0] == '-' {
				sign = -1
				prefix = prefix[1:]
			}
			n, ok := parseUint(prefix)
			if !ok || len(prefix) > 2 || n == 0 || n > 5 {
				return false
			}
			ord = sign * int(n)
		}
		r.WeekdayMask |= 1 << w
		r.WeekdayOrd[w] = int8(ord)
	}
	return true
}

// monthDayBit is the compact mask encoding: positive day d at bit d-1,
// negative day -d at bit 30+d (so -1 is bit 31 and -31 bit 61).
func monthDayBit(d int) uint64 {
	if d > 0 {
		return uint64(1) << (d - 1)
	}
	return uint64(1) << (30 + -d)
}

func monthDayCount(mask uint64) int {
	n := 0
	for mask != 0 {
		n += int(mask & 1)
		mask >>= 1
	}
	return n
}

func parseMonthDays(v string, r *Rule) bool {
	for _, tok := range strings.Split(v, ",") {
		sign := 1
		if strings.HasPrefix(tok, "+") {
			tok = tok[1:]
		} else if strings.HasPrefix(tok, "-") {
			sign = -1
			tok = tok[1:]
		}
		n, ok := parseUint(tok)
		if !ok || len(tok) > 2 || n == 0 || n > 31 {
			return false
		}
		d := sign * int(n)
		bit := monthDayBit(d)
		if r.MonthDayMask&bit != 0 {
			return false
		}
		r.MonthDayMask |= bit
	}
	return true
}

// parseExDates decodes one EXDATE property's comma-separated stamp list.
func parseExDates(params []parameter, value string) ([]Stamp, bool) {
	var out []Stamp
	for _, v := range strings.Split(value, ",") {
		st, why := stamp(params, v)
		if why != "" {
			return nil, false
		}
		out = append(out, st)
	}
	return out, len(out) > 0
}

// valueParameter extracts the one VALUE parameter a bounded property may
// carry. Duplicate VALUE parameters are ambiguous even when their values agree.
func valueParameter(params []parameter) (valueType string, present, duplicate bool) {
	for _, p := range params {
		if p.name != "VALUE" {
			continue
		}
		if present {
			duplicate = true
			continue
		}
		present = true
		if len(p.values) == 1 && !p.values[0].quoted {
			valueType = asciiUpper(p.values[0].text)
		}
	}
	return valueType, present, duplicate
}

func hasValueParameter(params []parameter) bool {
	_, present, _ := valueParameter(params)
	return present
}

// stampRefusal maps stamp-internal failure classes onto the property whose
// value refused. DTSTART keeps its historical TZID-specific name; the other
// properties already have property-level refusal names.
func stampRefusal(why, property string) string {
	if why == "tzid" && property == "dtstart" {
		return "dtstart-tzid"
	}
	return property
}

// definedStandardParameter names every parameter RFC 5545 itself defines.
// Parameter names are uppercased ASCII by the lexer. Names outside this set
// are iana-param/x-param other-param; names inside it are reserved even on a
// property whose grammar does not admit them.
func definedStandardParameter(name string) bool {
	switch name {
	case "ALTREP", "CN", "CUTYPE", "DELEGATED-FROM", "DELEGATED-TO", "DIR",
		"ENCODING", "FMTTYPE", "FBTYPE", "LANGUAGE", "MEMBER", "PARTSTAT",
		"RANGE", "RELATED", "RELTYPE", "ROLE", "RSVP", "SENT-BY", "TZID", "VALUE":
		return true
	}
	return false
}

func admitOnlyOtherParameters(params []parameter) bool {
	for _, p := range params {
		if definedStandardParameter(p.name) {
			return false
		}
	}
	return true
}

func admitSummaryParameters(params []parameter) bool {
	altrepSeen := false
	languageSeen := false
	for _, p := range params {
		switch p.name {
		case "ALTREP":
			if altrepSeen || len(p.values) != 1 || !p.values[0].quoted || !validURI(p.values[0].text) {
				return false
			}
			altrepSeen = true
		case "LANGUAGE":
			if languageSeen || len(p.values) != 1 || p.values[0].quoted || !tokenASCII(p.values[0].text) {
				return false
			}
			languageSeen = true
		default:
			if definedStandardParameter(p.name) {
				return false
			}
		}
	}
	return true
}

// stamp parses a DTSTART/DTEND/EXDATE parameter+value pair. The VALUE
// parameter selects the value domain before the digits are read. DATE-TIME is
// the RFC 5545 default for these properties, so a bare eight-digit DATE is
// malformed rather than an implicit DATE; only VALUE=DATE selects the DATE
// grammar. Leap-second value 60 is outside the bounded model and refuses —
// it is never aliased onto the following minute. Parameter admission is exact:
// VALUE, TZID and x/iana other-param may appear, while a defined standard
// parameter the stamp grammar does not admit refuses rather than being dropped
// as noise. Unsupported or unknown TZIDs name tzid; malformed digits name
// malformed.
func stamp(params []parameter, value string) (Stamp, string) {
	tzid := ""
	valueType, valueSeen, valueDuplicate := valueParameter(params)
	if valueDuplicate {
		return Stamp{}, "value"
	}
	if valueSeen && valueType != "DATE-TIME" && valueType != "DATE" {
		return Stamp{}, "value"
	}
	for _, p := range params {
		switch p.name {
		case "VALUE":
			// Already decoded above; its admission and multiplicity are exact.
			continue
		case "TZID":
			if len(p.values) != 1 || p.values[0].quoted {
				return Stamp{}, "tzid"
			}
			v := p.values[0].text
			if tzid != "" || v == "" || !validTZID(v) {
				return Stamp{}, "tzid"
			}
			tzid = v
		default:
			if p.name == "ENCODING" {
				return Stamp{}, "value"
			}
			if definedStandardParameter(p.name) {
				return Stamp{}, "param"
			}
		}
	}
	if valueType == "DATE" {
		if tzid != "" {
			return Stamp{}, "value"
		}
		return dateStamp(value)
	}
	st, why := dateTimeStamp(value)
	if why != "" {
		return Stamp{}, why
	}
	if st.UTC && tzid != "" {
		return Stamp{}, "malformed"
	}
	st.TZID = tzid
	return st, ""
}

// recurStamp parses the DATE-or-DATE-TIME value of RRULE's UNTIL part.
// Unlike the stamp properties, UNTIL has no default-property-value selector:
// its lexical grammar genuinely admits a bare DATE, and validateEvent later
// requires the resulting value type to match DTSTART.
func recurStamp(value string) (Stamp, string) {
	if len(value) == 8 && digits(value) {
		return dateStamp(value)
	}
	return dateTimeStamp(value)
}

// dateStamp is the strict DATE production: exactly yyyymmdd, with the
// proleptic-Gregorian month/day range enforced (including leap years).
func dateStamp(v string) (Stamp, string) {
	if len(v) != 8 {
		return Stamp{}, "malformed"
	}
	y, ok1 := ndigits(v[0:4], 4)
	mo, ok2 := ndigits(v[4:6], 2)
	d, ok3 := ndigits(v[6:8], 2)
	if !ok1 || !ok2 || !ok3 || mo < 1 || mo > 12 || d < 1 || d > daysInMonth(y, mo) {
		return Stamp{}, "malformed"
	}
	return Stamp{Wall: daysFromCivil(y, mo, d) * 86400, Date: true}, ""
}

// dateTimeStamp is the strict DATE-TIME production: exactly yyyymmddThhmmss
// with an optional capital-Z UTC designator. Whitespace is value data, not
// padding; lowercase t/z, ISO zone offsets, wrong digit counts, out-of-range
// fields, impossible ordinal dates, and leap-second 60 all refuse.
func dateTimeStamp(v string) (Stamp, string) {
	utc := false
	if strings.HasSuffix(v, "Z") {
		utc = true
		v = v[:len(v)-1]
	}
	if len(v) != 15 || v[8] != 'T' {
		return Stamp{}, "malformed"
	}
	y, ok1 := ndigits(v[0:4], 4)
	mo, ok2 := ndigits(v[4:6], 2)
	d, ok3 := ndigits(v[6:8], 2)
	h, ok4 := ndigits(v[9:11], 2)
	mi, ok5 := ndigits(v[11:13], 2)
	s, ok6 := ndigits(v[13:15], 2)
	if !ok1 || !ok2 || !ok3 || !ok4 || !ok5 || !ok6 ||
		mo < 1 || mo > 12 || d < 1 || d > daysInMonth(y, mo) ||
		h > 23 || mi > 59 || s > 59 {
		return Stamp{}, "malformed"
	}
	return Stamp{
		Wall: daysFromCivil(y, mo, d)*86400 + int64(h)*3600 + int64(mi)*60 + int64(s),
		UTC:  utc,
	}, ""
}

// validTZID bounds TZID to UTC and clockfmt's curated IANA names. A fixed
// UTC±HH:MM spelling is a clockfmt zone but not a TZID this subset accepts.
func validTZID(name string) bool {
	if name == "UTC" {
		return true
	}
	if !strings.Contains(name, "/") {
		return false
	}
	z, ok := clockfmt.Parse(name)
	return ok && clockfmt.Label(z) == name
}

// Emit encodes events as one VCALENDAR document. The emit is total over the
// model it accepts: an invalid or over-bound event fails the whole document,
// never a partial file.
func Emit(evs []Event) ([]byte, bool) {
	if len(evs) == 0 || len(evs) > MaxEvents {
		return nil, false
	}
	var b strings.Builder
	b.WriteString("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//VirelaiOS//ical//EN\r\n")
	for _, ev := range evs {
		if !ev.HasStart || validateEvent(&ev) != "" {
			return nil, false
		}
		sum, ok := escapeText(ev.Summary)
		if !ok {
			return nil, false
		}
		b.WriteString("BEGIN:VEVENT\r\n")
		if !writeStamp(&b, "DTSTART", ev.Start) {
			return nil, false
		}
		if ev.HasEnd && !writeStamp(&b, "DTEND", ev.End) {
			return nil, false
		}
		if ev.Summary != "" {
			b.WriteString("SUMMARY:")
			b.WriteString(sum)
			b.WriteString("\r\n")
		}
		if ev.Rule.Freq != FreqNone {
			rs, ok := ruleString(ev.Rule)
			if !ok {
				return nil, false
			}
			b.WriteString("RRULE:")
			b.WriteString(rs)
			b.WriteString("\r\n")
		}
		for _, x := range ev.ExDates {
			if !writeStamp(&b, "EXDATE", x) {
				return nil, false
			}
		}
		if ev.Off {
			b.WriteString("X-VIRELAI-OFF:TRUE\r\n")
		}
		if ev.HasNext {
			if ev.NextAt < 0 {
				return nil, false
			}
			b.WriteString("X-VIRELAI-NEXT:")
			writeUint(&b, uint64(ev.NextAt))
			b.WriteString("\r\n")
		}
		if ev.HasEditHHMM {
			if ev.EditHHMM < 0 || ev.EditHHMM > 2359 {
				return nil, false
			}
			b.WriteString("X-VIRELAI-HHMM:")
			writeUint(&b, uint64(ev.EditHHMM))
			b.WriteString("\r\n")
		}
		b.WriteString("END:VEVENT\r\n")
	}
	b.WriteString("END:VCALENDAR\r\n")
	return []byte(b.String()), true
}

// writeStamp writes one property with the parameters its stamp shape needs.
func writeStamp(b *strings.Builder, name string, st Stamp) bool {
	if !validStamp(st) {
		return false
	}
	b.WriteString(name)
	if st.Date {
		b.WriteString(";VALUE=DATE")
	} else if st.TZID != "" {
		b.WriteString(";TZID=")
		b.WriteString(st.TZID)
	}
	b.WriteByte(':')
	s, ok := stampString(st)
	if !ok {
		return false
	}
	b.WriteString(s)
	b.WriteString("\r\n")
	return true
}

// stampString renders only the value half of a Stamp.
func stampString(st Stamp) (string, bool) {
	if st.Wall < 0 {
		return "", false
	}
	y, mo, d := civilFromDays(st.Wall / 86400)
	if y < 0 || y > 9999 {
		return "", false
	}
	secs := st.Wall % 86400
	var buf [16]byte
	i := 0
	put := func(v, w int) {
		for k := w - 1; k >= 0; k-- {
			buf[i+k] = byte('0' + v%10)
			v /= 10
		}
		i += w
	}
	put(y, 4)
	put(mo, 2)
	put(d, 2)
	if st.Date {
		return string(buf[:i]), true
	}
	buf[i] = 'T'
	i++
	put(int(secs/3600), 2)
	put(int(secs/60%60), 2)
	put(int(secs%60), 2)
	if st.UTC {
		buf[i] = 'Z'
		i++
	}
	return string(buf[:i]), true
}

// ruleString is the deterministic emit spelling of the bounded rule model.
func ruleString(r Rule) (string, bool) {
	if !validRule(r) {
		return "", false
	}
	var b strings.Builder
	switch r.Freq {
	case FreqDaily:
		b.WriteString("FREQ=DAILY")
	case FreqWeekly:
		b.WriteString("FREQ=WEEKLY")
	case FreqMonthly:
		b.WriteString("FREQ=MONTHLY")
	default:
		return "", false
	}
	if r.WeekdayMask != 0 {
		b.WriteString(";BYDAY=")
		first := true
		for w := 0; w < 7; w++ {
			if r.WeekdayMask&(1<<w) == 0 {
				continue
			}
			if !first {
				b.WriteByte(',')
			}
			first = false
			if r.WeekdayOrd[w] != 0 {
				writeInt(&b, int(r.WeekdayOrd[w]))
			}
			b.WriteString(weekdayNames[w])
		}
	}
	if r.MonthDayMask != 0 {
		b.WriteString(";BYMONTHDAY=")
		first := true
		for d := 1; d <= 31; d++ {
			if r.MonthDayMask&monthDayBit(d) != 0 {
				if !first {
					b.WriteByte(',')
				}
				first = false
				writeInt(&b, d)
			}
		}
		for d := -1; d >= -31; d-- {
			if r.MonthDayMask&monthDayBit(d) != 0 {
				if !first {
					b.WriteByte(',')
				}
				first = false
				writeInt(&b, d)
			}
		}
	}
	if r.Count > 0 {
		b.WriteString(";COUNT=")
		writeInt(&b, r.Count)
	} else if r.HasUntil {
		u, ok := stampString(r.Until)
		if !ok {
			return "", false
		}
		b.WriteString(";UNTIL=")
		b.WriteString(u)
	}
	return b.String(), true
}

// escapeText renders a SUMMARY value's RFC 5545 TEXT escapes. A decoded
// newline is intentional TEXT data and re-escapes as \n; HTAB is WSP and
// remains raw. Other control bytes cannot round-trip and fail the emit.
func escapeText(s string) (string, bool) {
	if !utf8.ValidString(s) {
		return "", false
	}
	var b strings.Builder
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch {
		case c == '\n':
			b.WriteString("\\n")
		case c == '\t':
			b.WriteByte(c)
		case c < 0x20 || c == 0x7f:
			return "", false
		case c == '\\':
			b.WriteString("\\\\")
		case c == ',':
			b.WriteString("\\,")
		case c == ';':
			b.WriteString("\\;")
		default:
			b.WriteByte(c)
		}
	}
	return b.String(), true
}

// delimiterComponent reads the component token of a BEGIN/END line and
// reports whether the line is exactly the structural production. Component
// delimiters are not ordinary parameterized properties: any parameter half
// or suffix in the value is malformed structure. When a semicolon suffix is
// present, the prefix is still recovered as the intended component solely so
// the malformed block can be counted and refused by name rather than dropped.
func delimiterComponent(paramsPresent bool, value string) (component string, exact bool) {
	raw := asciiUpper(value)
	component = raw
	if i := strings.IndexByte(component, ';'); i >= 0 {
		component = component[:i]
	}
	return component, !paramsPresent && componentToken(raw)
}

// unescape resolves the RFC 5545 text escapes the model carries.
func unescape(s string) string {
	if !strings.ContainsRune(s, '\\') {
		return s
	}
	var b strings.Builder
	for i := 0; i < len(s); i++ {
		if s[i] == '\\' && i+1 < len(s) {
			i++
			switch s[i] {
			case 'n', 'N':
				b.WriteByte('\n')
			default:
				b.WriteByte(s[i])
			}
			continue
		}
		b.WriteByte(s[i])
	}
	return b.String()
}

func digits(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return len(s) > 0
}

func ndigits(s string, n int) (int, bool) {
	if len(s) != n || !digits(s) {
		return 0, false
	}
	v := 0
	for i := 0; i < n; i++ {
		v = v*10 + int(s[i]-'0')
	}
	return v, true
}

// parseUint is the strict non-negative decimal parse used by the bounded
// grammar; overflow refuses rather than wrapping.
func parseUint(s string) (uint64, bool) {
	if !digits(s) {
		return 0, false
	}
	var v uint64
	for i := 0; i < len(s); i++ {
		d := uint64(s[i] - '0')
		if v > (^uint64(0)-d)/10 {
			return 0, false
		}
		v = v*10 + d
	}
	return v, true
}

func writeUint(b *strings.Builder, v uint64) {
	if v == 0 {
		b.WriteByte('0')
		return
	}
	var tmp [20]byte
	i := len(tmp)
	for v > 0 {
		i--
		tmp[i] = byte('0' + v%10)
		v /= 10
	}
	b.Write(tmp[i:])
}

func writeInt(b *strings.Builder, v int) {
	if v < 0 {
		b.WriteByte('-')
		v = -v
	}
	writeUint(b, uint64(v))
}

func daysInMonth(y, m int) int {
	switch m {
	case 4, 6, 9, 11:
		return 30
	case 2:
		if (y%4 == 0 && y%100 != 0) || y%400 == 0 {
			return 29
		}
		return 28
	}
	return 31
}

// daysFromCivil is Hinnant's era-shifted algorithm: proleptic-Gregorian
// y/m/d as days since 1970-01-01.
func daysFromCivil(y, m, d int) int64 {
	if m <= 2 {
		y--
	}
	era := floorDiv(int64(y), 400)
	yoe := int64(y) - era*400
	mp := m - 3
	if mp < 0 {
		mp += 12
	}
	doy := (153*int64(mp)+2)/5 + int64(d-1)
	doe := yoe*365 + yoe/4 - yoe/100 + doy
	return era*146097 + doe - 719468
}

// civilFromDays is daysFromCivil's inverse.
func civilFromDays(z int64) (y, m, d int) {
	z += 719468
	era := floorDiv(z, 146097)
	doe := z - era*146097
	yoe := (doe - doe/1460 + doe/36524 - doe/146096) / 365
	y = int(yoe + era*400)
	doy := doe - (365*yoe + yoe/4 - yoe/100)
	mp := (5*doy + 2) / 153
	d = int(doy - (153*mp+2)/5 + 1)
	m = int(mp) + 3
	if m > 12 {
		m -= 12
		y++
	}
	return y, m, d
}

func floorDiv(a, b int64) int64 {
	q := a / b
	if a%b != 0 && (a < 0) != (b < 0) {
		q--
	}
	return q
}
