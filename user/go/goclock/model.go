package main

// model.go — M144a (#2794): the pure halves of the four tabs.
//
// Everything time-shaped the app decides is computed here against an
// injected clock so the host test drive is deterministic: the stopwatch
// counts monotonic nanoseconds (vsys.Nanotime's EL0 counter — a wall
// step must never move a measurement), while countdown and alarm
// deadlines are wall-clock seconds (vi.Now's epoch) because they name
// civil times the user can see.
import (
	"strings"

	"virelai/clockfmt"
	"virelai/ical"
)

// --- world -----------------------------------------------------------------

// worldZones returns the World tab's row list: the settings zone first,
// then clockfmt's curated fixed offsets. A fixed offset equal to the
// settings zone is dropped — two rows spelling the same zone tell the
// user nothing.
func worldZones(local clockfmt.Zone) []clockfmt.Zone {
	zones := make([]clockfmt.Zone, 0, len(clockfmt.Offsets)+1)
	zones = append(zones, local)
	for _, z := range clockfmt.Offsets {
		if z != local {
			zones = append(zones, z)
		}
	}
	return zones
}

// worldRow renders one World row: the shared formatter's
// "YYYY-MM-DD HH:MM:SS UTC±HH:MM" — the whole row IS the clockfmt string
// so the gate's host-computed expectation needs no second convention.
func worldRow(epoch int64, z clockfmt.Zone) string {
	return clockfmt.Format(epoch, z)
}

// --- stopwatch ---------------------------------------------------------------

// Stopwatch is a pause-able monotonic elapsed counter. acc banks the
// nanoseconds measured while paused; since is the last start stamp.
type Stopwatch struct {
	running bool
	acc     int64
	since   int64
	lapBase int64
	laps    []int64
}

// Running reports whether the watch is counting.
func (s *Stopwatch) Running() bool { return s.running }

// Elapsed returns nanoseconds measured as of now.
func (s *Stopwatch) Elapsed(now int64) int64 {
	if s.running {
		return s.acc + now - s.since
	}
	return s.acc
}

// Toggle starts a stopped watch or stops a running one at now.
func (s *Stopwatch) Toggle(now int64) {
	if s.running {
		s.acc += now - s.since
	} else {
		s.since = now
	}
	s.running = !s.running
}

// Lap records the running elapsed distance since the previous lap.
func (s *Stopwatch) Lap(now int64) (int64, bool) {
	if !s.running {
		return 0, false
	}
	total := s.Elapsed(now)
	lap := total - s.lapBase
	s.lapBase = total
	s.laps = append(s.laps, lap)
	return lap, true
}

// Reset stops the watch and zeroes the bank.
func (s *Stopwatch) Reset() {
	s.running = false
	s.acc = 0
	s.since = 0
	s.lapBase = 0
	s.laps = nil
}

// FormatElapsed renders nanos as H:MM:SS — sub-second precision is a
// fiction on a 1 Hz repaint, so the face drops it honestly.
func FormatElapsed(ns int64) string {
	if ns < 0 {
		ns = 0
	}
	s := ns / 1_000_000_000
	return itoa(s/3600) + ":" + two((s/60)%60) + ":" + two(s%60)
}

// FormatLap renders nanos as MM:SS.cc under an hour, H:MM:SS.cc past it.
func FormatLap(ns int64) string {
	if ns < 0 {
		ns = 0
	}
	cs := ns / 10_000_000
	s := cs / 100
	if s >= 3600 {
		return itoa(s/3600) + ":" + two((s/60)%60) + ":" + two(s%60) + "." + two(cs%100)
	}
	return two(s/60) + ":" + two(s%60) + "." + two(cs%100)
}

func lapRow(n int, ns int64) string {
	return "lap " + itoa(int64(n)) + "   " + FormatLap(ns)
}

func lapRows(laps []int64, max int) []string {
	if max <= 0 || len(laps) == 0 {
		return nil
	}
	oldest := len(laps) - max
	if oldest < 0 {
		oldest = 0
	}
	out := make([]string, 0, len(laps)-oldest)
	for i := len(laps) - 1; i >= oldest; i-- {
		out = append(out, lapRow(i+1, laps[i]))
	}
	return out
}

// itoa is the model's own non-negative integer render (the package stays
// free of vi for host tests).
func itoa(v int64) string {
	if v == 0 {
		return "0"
	}
	var b [20]byte
	i := len(b)
	for v > 0 {
		i--
		b[i] = byte('0' + v%10)
		v /= 10
	}
	return string(b[i:])
}

// two renders v (0..99) zero-padded to two digits.
func two(v int64) string {
	return string([]byte{byte('0' + v/10%10), byte('0' + v%10)})
}

// --- digit entry -----------------------------------------------------------

// DigitEntry accumulates the bounded decimal field the timer and alarm
// tabs type into: digits append at the right, backspace drops one, the
// cap refuses silently-overflowing input rather than wrapping it.
type DigitEntry struct {
	digits []byte
	max    int
}

// NewDigitEntry bounds the field at max digits.
func NewDigitEntry(max int) DigitEntry {
	return DigitEntry{max: max}
}

// Digit appends d (0..9); false when the field is full or d is not a digit.
func (e *DigitEntry) Digit(d int) bool {
	if d < 0 || d > 9 || len(e.digits) >= e.max {
		return false
	}
	e.digits = append(e.digits, byte('0'+d))
	return true
}

// Backspace drops the last digit; false on an empty field.
func (e *DigitEntry) Backspace() bool {
	if len(e.digits) == 0 {
		return false
	}
	e.digits = e.digits[:len(e.digits)-1]
	return true
}

// Clear empties the field.
func (e *DigitEntry) Clear() { e.digits = e.digits[:0] }

// Empty reports whether nothing is typed.
func (e *DigitEntry) Empty() bool { return len(e.digits) == 0 }

// Value is the accumulated number.
func (e *DigitEntry) Value() int {
	v := 0
	for _, b := range e.digits {
		v = v*10 + int(b-'0')
	}
	return v
}

// String is the raw typed digits.
func (e *DigitEntry) String() string { return string(e.digits) }

// --- countdown timer -----------------------------------------------------------

// maxTimerSeconds bounds a countdown: five digits of seconds, a little
// over a day — the entry cap is the bound, so this is documentation of
// what the field holds rather than a second check.
const timerEntryDigits = 5

// timerPresets is the preset row (M152b, #2916): one digit key picks an
// index and arms that many seconds immediately — 1, 3, 5, 10 or 25
// minutes. The custom-seconds entry survives behind 'e'.
var timerPresets = [5]int64{60, 180, 300, 600, 1500}

var timerPresetLabels = [5]string{"1m", "3m", "5m", "10m", "25m"}

// --- alarm -------------------------------------------------------------------

// alarmAt computes the next epoch at which the civil time in zone z reads
// h:m — today's occurrence when it is still ahead, tomorrow's otherwise.
// The zone's own civil day bounds the math, so a UTC+05:30 alarm lands on
// the user's 07:30, not UTC's; under a named zone the solve runs against
// the instant-dependent offset (M178c), so a 07:30 alarm set the night
// before a DST switch still rings at civil 07:30.
func alarmAt(now int64, z clockfmt.Zone, h, m int) int64 {
	c := clockfmt.At(now, z)
	target := int64(h)*3600 + int64(m)*60
	// The local wall clock at now is epoch + the offset now in force;
	// today's wall midnight plus the h:m target is the candidate wall.
	wallMidnight := now + clockfmt.Offset(now, z) -
		int64(c.Hour*3600+c.Minute*60+c.Second)
	t := localEpoch(wallMidnight+target, now, z)
	if t <= now {
		t = localEpoch(wallMidnight+86400+target, now, z)
	}
	return t
}

// localEpoch solves e + Offset(e, z) = wall for e: the wall reading is the
// user-facing civil time, the offset is what the zone charges at the
// answer. A fixed offset converges in one pass and lands exactly where the
// old dayStart arithmetic did; a named zone can step once mid-day (the
// twice-a-year transition), so the guess refines a few times. A wall time
// the transition skips or repeats pins to the transition's edge — an alarm
// set inside the spring gap fires at the jump, which is the honest answer.
func localEpoch(wall, guess int64, z clockfmt.Zone) int64 {
	_ = guess // the zone-aware solver in clockfmt needs no seed.
	return clockfmt.Epoch(wall, z)
}

// parseHHMM validates a four-digit HHMM field and splits it.
func parseHHMM(v int) (h, m int, ok bool) {
	if v < 0 || v > 9999 {
		return 0, 0, false
	}
	h, m = v/100, v%100
	if h > 23 || m > 59 {
		return 0, 0, false
	}
	return h, m, true
}

// --- alarms ------------------------------------------------------------------
//
// M227c (#4120): the tab is a bounded calendar-event list. The cap is
// the codec's whole-document bound; the multiplexer carries face + timer
// + one outstanding occurrence per row.
const MaxAlarms = 32

// dailyRepeat is the re-arm floor for a daily alarm: 86400 keeps a fire
// from ever ringing twice inside one day. The scheduler still uses it as
// a floor; the event cursor is authoritative for weekly/monthly/DST shape.
const dailyRepeat = 86400

// Alarm is one row of the Alarm tab: Event is the calendar model (summary,
// stamp shape, recurrence and the persisted arm/cursor extensions), while
// HHMM is the editable civil clock field the row UI speaks. HHMM is -1 on
// an all-day row. There are deliberately no mirrored Summary/Enabled/At
// fields: Event is authoritative and impossible states cannot diverge.
type Alarm struct {
	Event ical.Event
	HHMM  int
}

// cursorHorizon is the forward search bound for the next occurrence. The
// recurrence itself remains unbounded; this is only the scheduler cursor's
// probe window, sized past the worst EXDATE run at the slowest frequency.
const cursorHorizon = int64(4*366) * 86400

// setFreshCursor arms ev's first upcoming occurrence. A one-shot keeps a
// past start as its cursor so restore can late-fire it once; a recurring
// event freshly armed now starts at its next future occurrence.
func setFreshCursor(ev *ical.Event, now int64, local clockfmt.Zone) {
	start := ical.StampEpoch(ev.Start, local)
	from := start
	if ev.Rule.Freq != ical.FreqNone && start < now {
		from = now
	}
	occ, _ := ical.Expand(*ev, from, from+cursorHorizon, local, 1)
	if len(occ) == 0 {
		ev.NextAt, ev.HasNext = 0, false
		return
	}
	ev.NextAt, ev.HasNext = occ[0].At, true
}

// setCursorAfterFire advances a recurring event strictly past the fire
// instant; an exhausted recurrence simply has no next cursor.
func setCursorAfterFire(ev *ical.Event, now int64, local clockfmt.Zone) {
	occ, _ := ical.Expand(*ev, now+1, now+1+cursorHorizon, local, 1)
	if len(occ) == 0 {
		ev.NextAt, ev.HasNext = 0, false
		return
	}
	ev.NextAt, ev.HasNext = occ[0].At, true
}

// ensureCursor fills the cursor of an event imported from foreign ICS (or
// otherwise carried without Virelai's extension) as a fresh arm.
func ensureCursor(ev *ical.Event, now int64, local clockfmt.Zone) {
	if !ev.HasNext {
		setFreshCursor(ev, now, local)
	}
}

// setEventClock changes only the civil clock fields of a stamp, preserving
// its date and anchor kind (floating, UTC, or TZID).
func setEventClock(st *ical.Stamp, h, m int) {
	day := st.Wall - st.Wall%86400
	st.Wall = day + int64(h)*3600 + int64(m)*60
	// Editing an all-day row gives that date a reminder time; the row
	// honestly becomes a timed event rather than hiding a clock in a date.
	st.Date = false
}

// setEventCalendarClock applies the civil-clock edit to the whole event
// shape. A timed event only changes DTSTART. An all-day event becomes a
// timed floating event, so its date-shaped companions cross with it: DTEND
// keeps its date distance, and EXDATE/UNTIL continue to name the same
// recurrence days at the new reminder time. Leaving them as DATE values
// would make the event unencodable after the row had already changed.
func setEventCalendarClock(ev *ical.Event, h, m int) {
	wasAllDay := ev.Start.Date
	setEventClock(&ev.Start, h, m)
	if !wasAllDay {
		return
	}
	if ev.HasEnd && ev.End.Date {
		setEventClock(&ev.End, h, m)
	}
	if ev.Rule.HasUntil && ev.Rule.Until.Date {
		setEventClock(&ev.Rule.Until, h, m)
	}
	for i := range ev.ExDates {
		if ev.ExDates[i].Date {
			setEventClock(&ev.ExDates[i], h, m)
		}
	}
}

// editedAlarm is the staged form of an HHMM commit: the input row is left
// untouched, its ExDates slice is copied before any conversion, the cursor
// is recomputed in the event's anchor semantics, and the candidate must be
// emittable before the caller may install or report it.
func editedAlarm(al Alarm, hhmm int, now int64, local clockfmt.Zone) (Alarm, bool) {
	h, m, ok := parseHHMM(hhmm)
	if !ok || now < 0 {
		return Alarm{}, false
	}
	out := al
	if al.Event.ExDates != nil {
		out.Event.ExDates = append([]ical.Stamp(nil), al.Event.ExDates...)
	}
	out.HHMM = hhmm
	out.Event.EditHHMM, out.Event.HasEditHHMM = hhmm, true
	setEventCalendarClock(&out.Event, h, m)
	setFreshCursor(&out.Event, now, local)
	if _, ok := ical.Emit([]ical.Event{out.Event}); !ok {
		return Alarm{}, false
	}
	return out, true
}

// eventForTyped builds the floating local calendar event behind a newly
// typed HHMM row; at is the first instant alarmAt chose in the local zone.
func eventForTyped(at int64, daily bool, local clockfmt.Zone) ical.Event {
	c := clockfmt.At(at, local)
	c.Second = 0
	ev := ical.Event{
		Start:    ical.Stamp{Wall: clockfmt.Wall(c)},
		HasStart: true,
		NextAt:   at, HasNext: true,
		EditHHMM: c.Hour*100 + c.Minute, HasEditHHMM: true,
	}
	if daily {
		ev.Rule.Freq = ical.FreqDaily
	}
	return ev
}

// MaxSummary bounds the free-text field a row carries — the persisted
// record stays a short line and the face row fits its plate.
const MaxSummary = 48

// rowSummarySupported is the persisted row boundary: one bounded printable
// line. RFC TEXT can carry intentional newlines and HTAB, but GOCLOCK rows
// cannot display or edit them honestly, so they are a named import refusal
// rather than silently cleaned user data.
func rowSummarySupported(s string) bool {
	if len(s) > MaxSummary {
		return false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < 0x20 || s[i] == 0x7f {
			return false
		}
	}
	return true
}

// cleanSummary prepares a string for the field: control bytes drop (the
// record is one line and a face row is one line), then the tail
// truncates at the bound — the cut is the bound's answer, not a guess
// at the intent.
func cleanSummary(s string) string {
	var b strings.Builder
	for i := 0; i < len(s); i++ {
		if c := s[i]; c >= 0x20 && c != 0x7f {
			b.WriteByte(c)
		}
	}
	out := b.String()
	if len(out) > MaxSummary {
		out = out[:MaxSummary]
	}
	return out
}

// alarmIndex parses the deadline id of list row i ("alarm<i>") back into
// i — false for any other id (the timer's, the face's).
func alarmIndex(id string) (int, bool) {
	if len(id) <= 5 || id[:5] != "alarm" {
		return 0, false
	}
	n := 0
	for i := 5; i < len(id); i++ {
		if id[i] < '0' || id[i] > '9' {
			return 0, false
		}
		n = n*10 + int(id[i]-'0')
	}
	return n, true
}

// --- persisted alarms --------------------------------------------------------
//
// M144b (#2795) persisted the ONE armed daily alarm as `gocal1 <at>
// <hhmm>` on both carriers — the app's crash-safe share file and the
// seat's save_state blob. M152b (#2916) extends the record to the whole
// list: `gocal2 <n>` followed by n triples of `<at> <hhmm> <flags>`,
// where flags is `d` (daily) or `o` (once) plus `+` (enabled) or `-`
// (switched off). M193b (#3254) adds the per-row summary: `gocal3 <n>`
// keeps the same space-separated shape with a fourth token per row —
// the escaped summary, `\_` for none, space as `\s` and backslash as
// `\\` so the record stays one line:
//
//	gocal3 2 1792523400 0700 d+ Wake\sup 1792502700 0645 o- \_
//
// `at` is the armed instant as a wall-clock epoch so a start after the
// deadline can tell "still ahead" from "came due while we were off";
// `hhmm` is the civil field the user typed. `gocal1` and `gocal2`
// records still read — they decode as the summary-less rows they always
// were; `gocal3` is the only spelling written.

// alarmMagic versions the record: a blob or file whose framing does not
// match is refused whole, never guessed at.
const alarmMagic = "gocal1 "

const alarmListMagic = "gocal2 "

const alarmList3Magic = "gocal3 "

// hhmmString renders h:m as the typed four-digit field.
func hhmmString(h, m int) string {
	return two(int64(h)) + two(int64(m))
}

// encodeAlarms renders the v2 calendar store: one VCALENDAR carrying the
// rows' events plus their X-VIRELAI arm/cursor extensions. A list past
// MaxAlarms is refused — the bound is the contract, never truncated
// silently — and so is a row the codec cannot represent honestly.
func encodeAlarms(list []Alarm) []byte {
	if len(list) == 0 || len(list) > MaxAlarms {
		return nil
	}
	evs := make([]ical.Event, len(list))
	for i, al := range list {
		if !rowSummarySupported(al.Event.Summary) {
			return nil
		}
		evs[i] = al.Event
	}
	b, ok := ical.Emit(evs)
	if !ok {
		return nil
	}
	return b
}

// sumToken renders the record's summary token: `\_` for empty, else the
// printable bytes with space as `\s` and backslash as `\\`. A control
// byte — or a field past MaxSummary — fails the whole encode rather
// than writing a row the format cannot carry.
func sumToken(sum string) (string, bool) {
	if sum == "" {
		return `\_`, true
	}
	if len(sum) > MaxSummary {
		return "", false
	}
	var b strings.Builder
	for i := 0; i < len(sum); i++ {
		c := sum[i]
		switch {
		case c < 0x20 || c == 0x7f:
			return "", false
		case c == ' ':
			b.WriteString(`\s`)
		case c == '\\':
			b.WriteString(`\\`)
		default:
			b.WriteByte(c)
		}
	}
	return b.String(), true
}

// sumFromToken decodes the escaped token: `\_` is empty; `\\` and `\s`
// resolve to their bytes; any other escape or a control byte is a
// foreign record and refuses.
func sumFromToken(tok string) (string, bool) {
	if tok == `\_` {
		return "", true
	}
	var b strings.Builder
	for i := 0; i < len(tok); i++ {
		c := tok[i]
		if c == '\\' {
			i++
			if i >= len(tok) {
				return "", false
			}
			switch tok[i] {
			case 's':
				b.WriteByte(' ')
			case '\\':
				b.WriteByte('\\')
			default:
				return "", false
			}
			continue
		}
		if c < 0x20 || c == 0x7f {
			return "", false
		}
		b.WriteByte(c)
	}
	return b.String(), true
}

// decodeAlarms reads every framing the app ever wrote: the gocal3 list
// (with summaries), the gocal2 list it supersedes, and the gocal1
// single-record (which decodes as the one daily enabled alarm it always
// was). The legacy framings are boundary-converted through local because
// their HHMM field always meant the user's typed local civil time. Anything
// else refuses whole — torn writes and foreign blobs are "no state", never
// a guess.
func decodeAlarms(b []byte, local clockfmt.Zone) ([]Alarm, bool) {
	s := string(b)
	if strings.HasPrefix(s, "BEGIN:VCALENDAR") {
		r, ok := ical.ParseInZone(b, local)
		if !ok || len(r.Refusals) != 0 || r.Total != len(r.Events) || len(r.Events) > MaxAlarms {
			return nil, false
		}
		list := make([]Alarm, len(r.Events))
		for i, ev := range r.Events {
			if !rowSummarySupported(ev.Summary) {
				return nil, false
			}
			list[i] = alarmFromEvent(ev)
		}
		return list, true
	}
	if len(b) > 0 && b[len(b)-1] == '\n' {
		s = s[:len(s)-1]
	}
	if len(s) > len(alarmList3Magic) && s[:len(alarmList3Magic)] == alarmList3Magic {
		return decodeGocal3(s[len(alarmList3Magic):], local)
	}
	if len(s) > len(alarmListMagic) && s[:len(alarmListMagic)] == alarmListMagic {
		return decodeGocal2(s[len(alarmListMagic):], local)
	}
	if at, hhmm, ok := decodeAlarm([]byte(s)); ok {
		return []Alarm{legacyAlarm(at, hhmm, true, true, "", local)}, true
	}
	return nil, false
}

// alarmFromEvent wraps the calendar event as a row. The editable HHMM
// field speaks the event's own civil clock; all-day rows use -1.
func alarmFromEvent(ev ical.Event) Alarm {
	if ev.Start.Date {
		return Alarm{Event: ev, HHMM: -1}
	}
	if ev.HasEditHHMM {
		return Alarm{Event: ev, HHMM: ev.EditHHMM}
	}
	secs := ev.Start.Wall % 86400
	return Alarm{Event: ev, HHMM: int(secs/3600)*100 + int(secs/60%60)}
}

// legacyAlarm converts a gocal1/2/3 instant row into the v2 model without
// changing its meaning. The old record's HHMM was always a local civil
// field, so the converted DTSTART is floating local time on the civil date
// of the stored instant — never a UTC stamp, which would reinterpret the
// typed wall time in the wrong zone. The stored epoch remains the next-fire
// cursor, daily becomes FREQ=DAILY, and the arm extensions preserve the
// flags.
func legacyAlarm(at int64, hhmm int, daily, enabled bool, summary string, local clockfmt.Zone) Alarm {
	c := clockfmt.At(at, local)
	if h, m, ok := parseHHMM(hhmm); ok {
		c.Hour, c.Minute, c.Second = h, m, 0
	}
	ev := ical.Event{
		Summary: summary,
		Start:   ical.Stamp{Wall: clockfmt.Wall(c)}, HasStart: true,
		Off: !enabled, NextAt: at, HasNext: true,
		EditHHMM: hhmm, HasEditHHMM: true,
	}
	if daily {
		ev.Rule.Freq = ical.FreqDaily
	}
	return Alarm{Event: ev, HHMM: hhmm}
}

// splitTokens breaks the record body at its single-space separators.
func splitTokens(rest string) []string {
	var toks []string
	start := 0
	for i := 0; i <= len(rest); i++ {
		if i == len(rest) || rest[i] == ' ' {
			toks = append(toks, rest[start:i])
			start = i + 1
		}
	}
	return toks
}

// alarmFromFields decodes one row's `<at> <hhmm> <flags>` triple: a
// non-negative epoch, a valid HHMM field and the two-letter flag pair.
func alarmFromFields(atS, hmS, f string, local clockfmt.Zone) (Alarm, bool) {
	at, ok1 := atoiField(atS)
	hhmm, ok2 := atoiField(hmS)
	if !ok1 || !ok2 || len(f) != 2 {
		return Alarm{}, false
	}
	if _, _, ok3 := parseHHMM(int(hhmm)); !ok3 {
		return Alarm{}, false
	}
	daily := false
	switch f[0] {
	case 'd':
		daily = true
	case 'o':
	default:
		return Alarm{}, false
	}
	enabled := false
	switch f[1] {
	case '+':
		enabled = true
	case '-':
	default:
		return Alarm{}, false
	}
	return legacyAlarm(at, int(hhmm), daily, enabled, "", local), true
}

// decodeGocal3 parses `<n>` plus n row quadruples `<at> <hhmm> <flags>
// <sum>` — the gocal2 row plus its escaped summary token. A count that
// does not match the token count — or n past MaxAlarms — is a foreign
// record and refuses.
func decodeGocal3(rest string, local clockfmt.Zone) ([]Alarm, bool) {
	toks := splitTokens(rest)
	n, ok := atoiField(toks[0])
	if !ok || n > int64(MaxAlarms) || len(toks) != 1+4*int(n) {
		return nil, false
	}
	list := make([]Alarm, 0, n)
	for i := 0; i < int(n); i++ {
		al, ok := alarmFromFields(toks[1+4*i], toks[2+4*i], toks[3+4*i], local)
		if !ok {
			return nil, false
		}
		sum, ok := sumFromToken(toks[4+4*i])
		if !ok || len(sum) > MaxSummary {
			return nil, false
		}
		al.Event.Summary = sum
		list = append(list, al)
	}
	return list, true
}

// decodeGocal2 parses `<n> <at> <hhmm> <flags>…`: n decimal triples,
// each a non-negative epoch, a valid HHMM field and the two-letter
// flag pair. A count that does not match the token count — or n past
// MaxAlarms — is a foreign record and refuses.
func decodeGocal2(rest string, local clockfmt.Zone) ([]Alarm, bool) {
	toks := splitTokens(rest)
	n, ok := atoiField(toks[0])
	if !ok || n > int64(MaxAlarms) || len(toks) != 1+3*int(n) {
		return nil, false
	}
	list := make([]Alarm, 0, n)
	for i := 0; i < int(n); i++ {
		al, ok := alarmFromFields(toks[1+3*i], toks[2+3*i], toks[3+3*i], local)
		if !ok {
			return nil, false
		}
		list = append(list, al)
	}
	return list, true
}

// atoiField is the strict unsigned-decimal parse the records want:
// non-empty, all digits, no sign, and no silent int64 overflow.
func atoiField(s string) (int64, bool) {
	if len(s) == 0 {
		return 0, false
	}
	const maxInt64 = int64(1<<63 - 1)
	var v int64
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
		d := int64(s[i] - '0')
		if v > (maxInt64-d)/10 {
			return 0, false
		}
		v = v*10 + d
	}
	return v, true
}

// decodeAlarm is the total inverse of the gocal1 record: anything that
// is not exactly `gocal1 <digits> <HHMM>` refuses (ok=false) rather than
// trusting a torn or foreign record.
func decodeAlarm(b []byte) (at int64, hhmm int, ok bool) {
	s := string(b)
	if len(b) > 0 && b[len(b)-1] == '\n' {
		s = s[:len(s)-1]
	}
	if len(s) <= len(alarmMagic) || s[:len(alarmMagic)] != alarmMagic {
		return 0, 0, false
	}
	rest := s[len(alarmMagic):]
	sp := -1
	for i := 0; i < len(rest); i++ {
		if rest[i] == ' ' {
			sp = i
			break
		}
	}
	if sp <= 0 || sp+5 != len(rest) {
		return 0, 0, false
	}
	atStr, hmStr := rest[:sp], rest[sp+1:]
	var validAt bool
	at, validAt = atoiField(atStr)
	if !validAt {
		return 0, 0, false
	}
	v := 0
	for i := 0; i < 4; i++ {
		if hmStr[i] < '0' || hmStr[i] > '9' {
			return 0, 0, false
		}
		v = v*10 + int(hmStr[i]-'0')
	}
	if _, _, ok = parseHHMM(v); !ok {
		return 0, 0, false
	}
	return at, v, true
}
