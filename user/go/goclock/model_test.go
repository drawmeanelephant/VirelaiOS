package main

// model_test.go — host tests for the pure model halves: the world row
// list, the monotonic stopwatch, the bounded digit field, and the alarm's
// next-occurrence math in the settings zone's own civil day.
import (
	"reflect"
	"strings"
	"testing"

	"virelai/clockfmt"
	"virelai/ical"
	"virelai/vi"
)

func TestWorldZonesLocalFirst(t *testing.T) {
	zones := worldZones(clockfmt.UTC)
	if len(zones) == 0 || zones[0] != clockfmt.UTC {
		t.Fatalf("zones[0] = %v, want the settings zone (UTC) first", zones)
	}
	// UTC is in the curated list — it must appear exactly once.
	n := 0
	for _, z := range zones {
		if z == clockfmt.UTC {
			n++
		}
	}
	if n != 1 {
		t.Fatalf("UTC appears %d times, want 1 (settings row + no duplicate)", n)
	}
	if len(zones) != len(clockfmt.Offsets) {
		t.Fatalf("n = %d, want %d (settings + curated minus the dup)",
			len(zones), len(clockfmt.Offsets))
	}
}

func TestWorldZonesOffListLocal(t *testing.T) {
	// A hand-edited UTC+05:45 is a real zone but not in Offsets — it leads
	// and nothing is deduplicated.
	local, ok := clockfmt.Parse("UTC+05:45")
	if !ok {
		t.Fatal("UTC+05:45 must parse")
	}
	zones := worldZones(local)
	if zones[0] != local {
		t.Fatalf("zones[0] = %v, want %v", zones[0], local)
	}
	if len(zones) != len(clockfmt.Offsets)+1 {
		t.Fatalf("n = %d, want %d", len(zones), len(clockfmt.Offsets)+1)
	}
}

func TestWorldRowFormat(t *testing.T) {
	// 2026-10-20 12:00:00 UTC = epoch 1792497600.
	got := worldRow(1792497600, clockfmt.UTC)
	if got != "2026-10-20 12:00:00 UTC" {
		t.Fatalf("worldRow UTC = %q", got)
	}
	z, _ := clockfmt.Parse("UTC+01:00")
	if got := worldRow(1792497600, z); got != "2026-10-20 13:00:00 UTC+01:00" {
		t.Fatalf("worldRow +01:00 = %q", got)
	}
}

func TestStopwatch(t *testing.T) {
	var sw Stopwatch
	if sw.Running() || sw.Elapsed(5_000_000_000) != 0 {
		t.Fatal("fresh watch must read stopped zero")
	}
	sw.Toggle(1_000_000_000) // start at t=1s
	if !sw.Running() {
		t.Fatal("Toggle did not start")
	}
	if got := sw.Elapsed(4_500_000_000); got != 3_500_000_000 {
		t.Fatalf("Elapsed = %d, want 3.5s", got)
	}
	sw.Toggle(5_000_000_000) // pause at t=5s -> banked 4s
	if sw.Running() || sw.Elapsed(9_000_000_000) != 4_000_000_000 {
		t.Fatalf("paused watch reads %d, want 4s", sw.Elapsed(9_000_000_000))
	}
	sw.Toggle(10_000_000_000) // resume
	if got := sw.Elapsed(11_000_000_000); got != 5_000_000_000 {
		t.Fatalf("resumed Elapsed = %d, want 5s", got)
	}
	sw.Reset()
	if sw.Running() || sw.Elapsed(99) != 0 {
		t.Fatal("Reset must stop and zero")
	}
}

func TestFormatElapsed(t *testing.T) {
	for in, want := range map[int64]string{
		0:                                   "0:00:00",
		999_000_000:                         "0:00:00", // sub-second drops: the face is 1 Hz
		1_000_000_000:                       "0:00:01",
		61_000_000_000:                      "0:01:01",
		3_599_000_000_000:                   "0:59:59",
		3_600_000_000_000:                   "1:00:00",
		36_000_000_000_000 + 61_000_000_000: "10:01:01",
	} {
		if got := FormatElapsed(in); got != want {
			t.Fatalf("FormatElapsed(%d) = %q, want %q", in, got, want)
		}
	}
}

// A lap is the running elapsed distance since the previous lap. Pauses do
// not count because Elapsed itself does not count them; a paused watch
// refuses Lap rather than minting a row whose clock is not moving.
func TestStopwatchLaps(t *testing.T) {
	var sw Stopwatch
	if _, ok := sw.Lap(0); ok {
		t.Fatal("a stopped watch must refuse Lap")
	}
	sw.Toggle(1_000_000_000) // start at t=1s
	lap, ok := sw.Lap(2_200_000_000)
	if !ok || lap != 1_200_000_000 {
		t.Fatalf("first Lap = %d,%v, want 1.2s,true", lap, ok)
	}
	sw.Toggle(3_000_000_000) // pause at t=3s, 2s measured
	if _, ok := sw.Lap(4_000_000_000); ok {
		t.Fatal("a paused watch must refuse Lap")
	}
	sw.Toggle(5_000_000_000) // resume; pause time is outside the measurement
	lap, ok = sw.Lap(5_500_000_000)
	if !ok || lap != 1_300_000_000 {
		t.Fatalf("second Lap = %d,%v, want 1.3s,true", lap, ok)
	}
	if len(sw.laps) != 2 || sw.laps[0] != 1_200_000_000 || sw.laps[1] != 1_300_000_000 {
		t.Fatalf("laps = %v, want [1.2s 1.3s]", sw.laps)
	}
	sw.Reset()
	if len(sw.laps) != 0 {
		t.Fatalf("Reset kept %d laps, want none", len(sw.laps))
	}
	sw.Toggle(10_000_000_000)
	lap, ok = sw.Lap(11_000_000_000)
	if !ok || lap != 1_000_000_000 {
		t.Fatalf("post-reset Lap = %d,%v, want 1s,true", lap, ok)
	}
}

// Lap rows carry centiseconds: the big face repaints at 1 Hz, but the lap
// instant itself is a real monotonic measurement and the design rows speak
// MM:SS.cc (hours prefix only once a lap crosses an hour).
func TestFormatLap(t *testing.T) {
	for in, want := range map[int64]string{
		0:                  "00:00.00",
		9_999_999:          "00:00.00", // sub-centisecond floors, never rounds up
		10_000_000:         "00:00.01",
		58_200_000_000:     "00:58.20",
		60_120_000_000:     "01:00.12",
		3_599_990_000_000:  "59:59.99",
		3_600_000_000_000:  "1:00:00.00",
		36_610_100_000_000: "10:10:10.10",
		-1:                 "00:00.00",
	} {
		if got := FormatLap(in); got != want {
			t.Fatalf("FormatLap(%d) = %q, want %q", in, got, want)
		}
	}
	if got := lapRow(3, 58_200_000_000); got != "lap 3   00:58.20" {
		t.Fatalf("lapRow = %q", got)
	}
}

func TestLapRowsNewestFirst(t *testing.T) {
	rows := lapRows([]int64{60_120_000_000, 59_840_000_000, 58_200_000_000}, 11)
	want := []string{"lap 3   00:58.20", "lap 2   00:59.84", "lap 1   01:00.12"}
	if len(rows) != len(want) {
		t.Fatalf("lapRows len = %d, want %d (%v)", len(rows), len(want), rows)
	}
	for i := range want {
		if rows[i] != want[i] {
			t.Fatalf("lapRows[%d] = %q, want %q", i, rows[i], want[i])
		}
	}
	rows = lapRows([]int64{1, 2, 3}, 2)
	if len(rows) != 2 || rows[0] != "lap 3   00:00.00" || rows[1] != "lap 2   00:00.00" {
		t.Fatalf("capped lapRows = %v", rows)
	}
}

func TestDigitEntry(t *testing.T) {
	e := NewDigitEntry(4)
	for _, d := range []int{0, 7, 3, 0} {
		if !e.Digit(d) {
			t.Fatalf("Digit(%d) refused", d)
		}
	}
	if e.Digit(5) {
		t.Fatal("the 5th digit must be refused — the field is bounded")
	}
	if e.Value() != 730 {
		t.Fatalf("Value = %d, want 730", e.Value())
	}
	if !e.Backspace() || e.Value() != 73 {
		t.Fatalf("Backspace leaves %d, want 73", e.Value())
	}
	e.Clear()
	if !e.Empty() || e.Backspace() {
		t.Fatal("cleared field must be empty and refuse backspace")
	}
}

func TestParseHHMM(t *testing.T) {
	for _, c := range [][4]int{
		{0, 0, 0, 1}, {730, 7, 30, 1}, {2359, 23, 59, 1},
		{2460, 0, 0, 0}, {1261, 0, 0, 0}, {9999, 0, 0, 0},
	} {
		h, m, ok := parseHHMM(c[0])
		if h != c[1] || m != c[2] || ok != (c[3] == 1) {
			t.Fatalf("parseHHMM(%d) = %d,%d,%v", c[0], h, m, ok)
		}
	}
}

// The alarm lands on the next civil h:m IN THE SETTINGS ZONE — a UTC+05:30
// alarm computes against the user's own day, not UTC's.
func TestAlarmAt(t *testing.T) {
	// 2026-10-20 12:00:00 UTC.
	now := int64(1792497600)
	if got := alarmAt(now, clockfmt.UTC, 12, 30); got != now+1800 {
		t.Fatalf("alarmAt 12:30 today = %d, want %d", got, now+1800)
	}
	if got := alarmAt(now, clockfmt.UTC, 11, 0); got != now+82800 {
		t.Fatalf("alarmAt 11:00 (past) = %d, want %d (tomorrow)", got, now+82800)
	}
	// UTC+05:30: local reads 17:30, so 18:00 is still ahead by 1800 s.
	z, _ := clockfmt.Parse("UTC+05:30")
	if got := alarmAt(now, z, 18, 0); got != now+1800 {
		t.Fatalf("alarmAt 18:00 in UTC+05:30 = %d, want %d", got, now+1800)
	}
	// And 17:00 already passed locally: the alarm lands tomorrow.
	if got := alarmAt(now, z, 17, 0); got != now+84600 {
		t.Fatalf("alarmAt 17:00 in UTC+05:30 = %d, want %d", got, now+84600)
	}
}

// utcAlarm is the test fixture for a genuinely UTC-anchored imported
// event — deliberately distinct from legacyAlarm, whose gocal rows mean
// typed local civil time.
func utcAlarm(at int64, hhmm int, daily, enabled bool, summary string) Alarm {
	ev := ical.Event{
		Summary: summary,
		Start:   ical.Stamp{Wall: at, UTC: true}, HasStart: true,
		Off: !enabled, NextAt: at, HasNext: true,
		EditHHMM: hhmm, HasEditHHMM: true,
	}
	if daily {
		ev.Rule.Freq = ical.FreqDaily
	}
	return Alarm{Event: ev, HHMM: hhmm}
}

// The gocal3 list record (M193b): `gocal3 <n>` plus n `<at> <hhmm>
// <flags> <sum>` quadruples — flags as before (d|o, +|-), <sum> the
// escaped summary token (`\_` for none, `\s` for space, `\\` for
// backslash). Round-trips byte-exact, summaries included.
func TestAlarmStoreRoundTrip(t *testing.T) {
	list := []Alarm{
		utcAlarm(1792497600, 2359, true, true, ""),
		utcAlarm(1792500000, 645, false, true, "Wake up"),
		utcAlarm(1792510000, 1920, true, false, `a\b c`),
	}
	b := encodeAlarms(list)
	if b == nil || !strings.Contains(string(b), "BEGIN:VCALENDAR") ||
		!strings.Contains(string(b), "X-VIRELAI-OFF:TRUE") {
		t.Fatalf("encodeAlarms = %q", b)
	}
	got, ok := decodeAlarms(b, clockfmt.UTC)
	if !ok || len(got) != len(list) {
		t.Fatalf("decodeAlarms = %v,%v", got, ok)
	}
	for i := range list {
		if !reflect.DeepEqual(got[i].Event, list[i].Event) || got[i].HHMM != list[i].HHMM {
			t.Fatalf("row %d = %+v, want %+v", i, got[i], list[i])
		}
	}
}

func TestGocal3StillReads(t *testing.T) {
	got, ok := decodeAlarms([]byte(`gocal3 3 1792497600 2359 d+ \_ 1792500000 0645 o+ Wake\sup 1792510000 1920 d- a\\b\sc`), clockfmt.UTC)
	if !ok || len(got) != 3 {
		t.Fatalf("decodeAlarms gocal3 = %v,%v", got, ok)
	}
	if got[0].Event.Rule.Freq != ical.FreqDaily || got[0].Event.Off ||
		got[1].Event.Summary != "Wake up" || !got[2].Event.Off || got[2].Event.Summary != `a\b c` {
		t.Fatalf("gocal3 rows=%+v", got)
	}
	if got, ok = decodeAlarms([]byte(`gocal3 1 1792497600 2359 d+ \_`+"\n"), clockfmt.UTC); !ok || len(got) != 1 {
		t.Fatalf("decodeAlarms trailing-newline = %v,%v", got, ok)
	}
}

// gocal2 still reads: the M152b list framing decodes as the same rows
// with empty summaries — the file an older app last wrote.
func TestGocal2StillReads(t *testing.T) {
	got, ok := decodeAlarms([]byte("gocal2 2 1792497600 2359 d+ 1792500000 0645 o-"), clockfmt.UTC)
	if !ok || len(got) != 2 {
		t.Fatalf("decodeAlarms gocal2 = %v,%v", got, ok)
	}
	if got[0].Event.NextAt != 1792497600 || got[0].HHMM != 2359 ||
		got[0].Event.Rule.Freq != ical.FreqDaily || got[0].Event.Off ||
		got[1].Event.NextAt != 1792500000 || got[1].HHMM != 645 ||
		got[1].Event.Rule.Freq != ical.FreqNone || !got[1].Event.Off {
		t.Fatalf("gocal2 rows=%+v", got)
	}
}

// gocal1 still reads: the single-record format decodes as the one daily
// enabled alarm it always was — the M144b file a v1 app last wrote.

func TestRecurringFireRearmsDeadline(t *testing.T) {
	local := clockfmt.UTC
	start := clockfmt.Wall(clockfmt.Civil{Year: 2026, Month: 10, Day: 29, Hour: 9})
	ev := ical.Event{
		Summary:  "standup",
		Start:    ical.Stamp{Wall: start, UTC: true},
		HasStart: true,
		Rule:     ical.Rule{Freq: ical.FreqDaily},
	}
	setFreshCursor(&ev, start-10, local)
	list := []Alarm{{Event: ev, HHMM: 900}}
	sc := Sched{}
	if !syncAlarmsInList(&sc, list) {
		t.Fatal("initial recurring deadline did not arm")
	}
	now := ev.NextAt
	fired := sc.Fire(now)
	if len(fired) != 1 {
		t.Fatalf("fired len=%d want 1", len(fired))
	}
	if !markFiredAlarmInList(list, fired[0].ID, now, local) {
		t.Fatal("recurring fire did not change the row")
	}
	if !syncAlarmsInList(&sc, list) {
		t.Fatal("post-fire re-sync failed")
	}
	if !sc.Armed(alarmID(0)) {
		t.Fatalf("recurring alarm was not re-armed; event=%+v", list[0].Event)
	}
	if list[0].Event.NextAt <= now {
		t.Fatalf("cursor did not advance past fire: now=%d next=%d", now, list[0].Event.NextAt)
	}
	blob := encodeAlarms(list)
	if blob == nil {
		t.Fatal("fired recurring row did not encode")
	}
	reopened, ok := decodeAlarms(blob, clockfmt.UTC)
	if !ok || len(reopened) != 1 {
		t.Fatalf("reopened store = %v,%v", reopened, ok)
	}
	if reopened[0].Event.NextAt != list[0].Event.NextAt {
		t.Fatalf("reopened cursor = %d, want %d", reopened[0].Event.NextAt, list[0].Event.NextAt)
	}
	reopenSched := Sched{}
	if !syncAlarmsInList(&reopenSched, reopened) {
		t.Fatal("reopened recurring deadline did not arm")
	}
	if fired := reopenSched.Fire(now); len(fired) != 0 {
		t.Fatalf("reopened store refired %v at the consumed instant", fired)
	}
}

func TestGocal1StillReads(t *testing.T) {
	got, ok := decodeAlarms([]byte("gocal1 1792497600 2359"), clockfmt.UTC)
	if !ok || len(got) != 1 {
		t.Fatalf("decodeAlarms gocal1 = %v,%v", got, ok)
	}
	al := got[0]
	if al.Event.NextAt != 1792497600 || al.HHMM != 2359 || al.Event.Rule.Freq != ical.FreqDaily || al.Event.Off {
		t.Fatalf("gocal1 decodes %+v, want armed daily 23:59", al)
	}
}

// Anything that is not exactly the gocal1 record or the gocal2 list
// refuses whole — a torn write, a foreign blob, a bad civil field or a
// count that lies are all "no state".
func TestAlarmRecordRefusals(t *testing.T) {
	for _, s := range []string{
		"", "gocal1", "gocal1 1", "gocal1 1 235",
		"gocal1 1 23590", "gocal1 x 2359", "gocal1 1 2460", "gocal1 -1 2359",
		" gocal1 1 2359", "gocal1 1 2359 extra", "gocal2",
		"gocal2 x", "gocal2 1", "gocal2 1 1 2359",
		"gocal2 1 1 2359 d+ extra", "gocal2 2 1 2359 d+",
		"gocal2 33 1 0000 d+",
		"gocal2 1 x 2359 d+", "gocal2 1 1 2460 d+", "gocal2 1 -1 2359 d+",
		"gocal2 1 1 2359 dd", "gocal2 1 1 2359 dx", "gocal2 1 1 2359 x+",
		"gocal2  1 1 2359 d+", "gocal2 1  1 2359 d+",
		"gocal3", "gocal3 x", "gocal3 1", "gocal3 1 1 2359 d+",
		"gocal3 1 1 2359 d+ \\_ extra", "gocal3 2 1 2359 d+ \\_",
		"gocal3 1 1 2359 d+ a\\", "gocal3 1 1 2359 d+ a\\xb",
		"gocal3 1 1 2359 d+ \\_ \\_",
	} {
		if _, ok := decodeAlarms([]byte(s), clockfmt.UTC); ok {
			t.Fatalf("decodeAlarms(%q) = ok, want refused", s)
		}
	}
	if encodeAlarms(make([]Alarm, MaxAlarms+1)) != nil {
		t.Fatal("encodeAlarms must refuse a list past MaxAlarms")
	}
	if encodeAlarms([]Alarm{{Event: ical.Event{Start: ical.Stamp{Wall: -1, UTC: true}, HasStart: true}, HHMM: 2359}}) != nil {
		t.Fatal("encodeAlarms must refuse a negative at or a bad HHMM")
	}
	// A summary the record cannot carry fails the whole encode.
	if encodeAlarms([]Alarm{{Event: ical.Event{Summary: "a\nb", Start: ical.Stamp{Wall: 1, UTC: true}, HasStart: true}, HHMM: 1}}) != nil {
		t.Fatal("encodeAlarms must refuse a control-byte summary")
	}
	if encodeAlarms([]Alarm{{Event: ical.Event{Summary: strings.Repeat("x", MaxSummary+1), Start: ical.Stamp{Wall: 1, UTC: true}, HasStart: true}, HHMM: 1}}) != nil {
		t.Fatal("encodeAlarms must refuse a summary past MaxSummary")
	}
}

func TestLegacyIntegerFieldsRejectInt64Overflow(t *testing.T) {
	record := func(n string) string {
		return "gocal2 1 " + n + " 0000 o+"
	}
	for _, c := range []struct {
		text string
		want int64
	}{
		{"0", 0},
		{"1", 1},
		{"9223372036854775806", 9223372036854775806},
		{"9223372036854775807", 9223372036854775807},
		{"0009223372036854775807", 9223372036854775807},
	} {
		got, ok := decodeAlarms([]byte(record(c.text)), clockfmt.UTC)
		if !ok || len(got) != 1 || got[0].Event.NextAt != c.want {
			t.Errorf("%s decoded=%+v ok=%v, want NextAt %d", c.text, got, ok, c.want)
		}
	}
	for _, text := range []string{
		"9223372036854775808",
		"92233720368547758070",
		"18446744073709551615",
		"18446744073709551616",
		"999999999999999999999999999999",
	} {
		if got, ok := decodeAlarms([]byte(record(text)), clockfmt.UTC); ok {
			t.Errorf("gocal2 at=%s decoded=%+v ok=true, want int64-overflow refusal", text, got)
		}
		if got, ok := decodeAlarms([]byte("gocal3 1 "+text+" 0000 o+ \\_"), clockfmt.UTC); ok {
			t.Errorf("gocal3 at=%s decoded=%+v ok=true, want int64-overflow refusal", text, got)
		}
		if got, ok := decodeAlarms([]byte("gocal1 "+text+" 0000"), clockfmt.UTC); ok {
			t.Errorf("gocal1 at=%s decoded=%+v ok=true, want int64-overflow refusal", text, got)
		}
	}
	if v, ok := atoiField("9223372036854775807"); !ok || v != 9223372036854775807 {
		t.Errorf("atoiField max = %d,%v", v, ok)
	}
	if v, ok := atoiField("9223372036854775808"); ok {
		t.Errorf("atoiField overflow = %d,true", v)
	}
}

// Editing an all-day row converts every date-shaped companion with
// DTSTART. The reviewed failure mode left DTEND/EXDATE/UNTIL as DATE
// values, so the UI printed a successful edit whose document then could
// not encode. This drives the real UI commit and requires the installed
// list to remain emittable.
func TestCommitAlarmEditAllDayStaysEncodable(t *testing.T) {
	day := clockfmt.Wall(clockfmt.Civil{Year: 2027, Month: 6, Day: 17})
	ev := ical.Event{
		Summary: "All-day thing",
		Start:   ical.Stamp{Wall: day, Date: true}, HasStart: true,
		End: ical.Stamp{Wall: day + 86400, Date: true}, HasEnd: true,
		Rule: ical.Rule{Freq: ical.FreqDaily,
			Until: ical.Stamp{Wall: day + 3*86400, Date: true}, HasUntil: true},
		ExDates: []ical.Stamp{{Wall: day + 86400, Date: true}},
	}
	saved := alarmFileWrite
	defer func() { alarmFileWrite = saved }()
	var blob []byte
	alarmFileWrite = func(_ string, b []byte) int64 {
		blob = append([]byte{}, b...)
		return 0
	}
	a := &app{
		alarms:   []Alarm{{Event: ev, HHMM: -1}},
		alarmSel: 0, alarmEdit: true,
		local: clockfmt.UTC,
		now:   func() int64 { return 1 },
	}
	a.entry[tabAlarm-tabTimer] = NewDigitEntry(4)
	for _, d := range []int{0, 9, 0, 0} {
		a.entryFor(tabAlarm).Digit(d)
	}
	if !a.commitAlarmEdit() {
		t.Fatal("all-day edit refused a convertible event")
	}
	got := a.alarms[0].Event
	if got.Start.Date || got.End.Date || got.Rule.Until.Date || got.ExDates[0].Date {
		t.Fatalf("date-shaped companions survived edit: %+v", got)
	}
	if got.Start.Wall%86400 != 9*3600 || got.End.Wall%86400 != 9*3600 ||
		got.Rule.Until.Wall%86400 != 9*3600 || got.ExDates[0].Wall%86400 != 9*3600 {
		t.Fatalf("companions did not follow the 09:00 edit: %+v", got)
	}
	if encodeAlarms(a.alarms) == nil || len(blob) == 0 {
		t.Fatalf("edited all-day row is not durable: encode=%v blob=%d",
			encodeAlarms(a.alarms) != nil, len(blob))
	}
}

// Legacy gocal rows carry a typed LOCAL HHMM, not a UTC wall time. Decode
// converts them to floating local calendar events in every legacy framing;
// editing the same 0700 in New York therefore re-anchors to 07:00 New
// York (12:00Z in January), not 07:00Z.
func TestLegacyRowsKeepHHMMInLocalZone(t *testing.T) {
	ny, ok := clockfmt.Parse("America/New_York")
	if !ok {
		t.Fatal("America/New_York must parse")
	}
	records := map[string]string{
		"gocal1": "gocal1 1799150400 0700",
		"gocal2": "gocal2 1 1799150400 0700 d+",
		"gocal3": `gocal3 1 1799150400 0700 d+ \_`,
	}
	for name, record := range records {
		list, ok := decodeAlarms([]byte(record), ny)
		if !ok || len(list) != 1 {
			t.Fatalf("%s decode=%v,%v", name, list, ok)
		}
		ev := list[0].Event
		if ev.Start.UTC || ev.Start.TZID != "" || ev.Start.Date {
			t.Fatalf("%s legacy start did not become floating local: %+v", name, ev.Start)
		}
		if at := ical.StampEpoch(ev.Start, ny); at != 1799150400 {
			t.Fatalf("%s converted start epoch=%d, want 1799150400", name, at)
		}
		row, ok := editedAlarm(list[0], 700, 1799150400+60, ny)
		if !ok {
			t.Fatalf("%s edit refused", name)
		}
		if row.Event.NextAt != 1799236800 {
			t.Fatalf("%s edited next=%d, want 1799236800 (2027-01-06 07:00 New York)",
				name, row.Event.NextAt)
		}
	}
}

// cleanSummary: control bytes drop, the tail truncates at the bound —
// the field is one bounded line wherever it is set.
func TestCleanSummary(t *testing.T) {
	if got := cleanSummary("a\nb\rc\td"); got != "abcd" {
		t.Fatalf("cleanSummary ctl = %q", got)
	}
	long := strings.Repeat("x", MaxSummary+20)
	if got := cleanSummary(long); len(got) != MaxSummary {
		t.Fatalf("cleanSummary bound = %d, want %d", len(got), MaxSummary)
	}
}

// --- M178c (#3146): the named-zone row ----------------------------------------

// TestWorldZonesNamedLocal: a named zone leads the row list like a fixed
// one and never collides with the curated offsets — the sentinel encoding
// keeps `z != local` honest.
func TestWorldZonesNamedLocal(t *testing.T) {
	local, ok := clockfmt.Parse("Europe/Berlin")
	if !ok {
		t.Fatal("Europe/Berlin must parse")
	}
	zones := worldZones(local)
	if zones[0] != local {
		t.Fatalf("zones[0] = %v, want the settings zone first", zones[0])
	}
	if len(zones) != len(clockfmt.Offsets)+1 {
		t.Fatalf("n = %d, want %d", len(zones), len(clockfmt.Offsets)+1)
	}
}

// TestWorldRowNamedZone: the World row is the whole clockfmt string, so a
// named row shows the instant's abbreviation and offset.
func TestWorldRowNamedZone(t *testing.T) {
	berlin, _ := clockfmt.Parse("Europe/Berlin")
	// 2026-10-20 12:00:00 UTC = epoch 1792497600; Berlin is still CEST.
	if got := worldRow(1792497600, berlin); got != "2026-10-20 14:00:00 CEST UTC+02:00" {
		t.Fatalf("worldRow Berlin = %q", got)
	}
}

// TestAlarmAtFollowsTheNamedOffset pins the alarm solve against the
// instant-dependent offset: on the 2026-10-25 fall-back day a Berlin 07:30
// rings at 06:30 UTC (CET, not CEST), and on an ordinary July day a 13:45
// rings at 11:45 UTC (CEST). Expected epochs computed with host zoneinfo.
func TestAlarmAtFollowsTheNamedOffset(t *testing.T) {
	berlin, _ := clockfmt.Parse("Europe/Berlin")
	// now = 2026-10-24 20:00:00 UTC — Berlin reads 22:00 CEST on the
	// Saturday; tomorrow's 07:30 lands past the 01:00 UTC transition in
	// CET, so the naive +86400 would ring an hour early.
	if got := alarmAt(1792872000, berlin, 7, 30); got != 1792909800 {
		t.Fatalf("alarmAt over the fall-back = %d, want 1792909800 (07:30 CET)", got)
	}
	// now = 2026-07-15 10:00:00 UTC — 12:00 CEST; today's 13:45 is ahead.
	if got := alarmAt(1784109600, berlin, 13, 45); got != 1784115900 {
		t.Fatalf("alarmAt same-day = %d, want 1784115900 (13:45 CEST)", got)
	}
	// The UTC check stays: alarmAt's old behaviour is intact on UTC —
	// now = 2026-10-20 11:30 UTC, 12:00 today is 1800 s out.
	if got := alarmAt(1792495800, clockfmt.UTC, 12, 0); got != 1792497600 {
		t.Fatalf("alarmAt UTC = %d, want 1792497600", got)
	}
}

// --- #3782: alarm labels -----------------------------------------------------

// TestAlarmLabelCommit: 'l' arms the appkit prompt on the picked row,
// the committed answer lands cleaned onto the row and into the
// persisted record's escaped token, an empty commit clears the label,
// and a cancelled prompt changes nothing.
func TestAlarmLabelCommit(t *testing.T) {
	saved := alarmFileWrite
	defer func() { alarmFileWrite = saved }()
	var blob []byte
	alarmFileWrite = func(_ string, b []byte) int64 {
		blob = append([]byte{}, b...)
		return 0
	}
	a := &app{alarms: []Alarm{
		utcAlarm(1792502700, 645, true, true, ""),
	}}
	// An empty list has no picked row — the prompt refuses.
	if (&app{}).openLabelPrompt() {
		t.Fatal("the label prompt must refuse an empty list")
	}
	if !a.openLabelPrompt() || a.dlg == nil || !a.dlg.Open {
		t.Fatal("'l' must arm the label prompt on the picked row")
	}
	if a.dlg.Input != "" {
		t.Fatalf("an unlabeled row's prompt starts empty, got %q", a.dlg.Input)
	}
	// While the prompt is open it owns the events: 'x' types into the
	// field through handle(), it does not delete the row.
	a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x1b, Arg1: 'x'})
	if a.dlg == nil || a.dlg.Input != "x" || len(a.alarms) != 1 {
		t.Fatalf("the open prompt must own 'x' (input=%q rows=%d)",
			a.dlg.Input, len(a.alarms))
	}
	// Return commits: the row carries the cleaned label and the record
	// republishes with the escaped token.
	a.handle(vi.Event{Kind: vi.EvKeyDown, Arg0: 0x28, Arg1: '\r'})
	if a.dlg != nil {
		t.Fatal("the prompt must close on Return")
	}
	if a.alarms[0].Event.Summary != "x" {
		t.Fatalf("committed label = %q, want x", a.alarms[0].Event.Summary)
	}
	if !strings.Contains(string(blob), "SUMMARY:x") {
		t.Fatalf("persisted record = %q, want the label's token", blob)
	}
	// A reopen preloads the label — a rename is a tweak — and an empty
	// answer clears it.
	if !a.openLabelPrompt() || a.dlg.Input != "x" {
		t.Fatalf("rename preloads the label, got %q", a.dlg.Input)
	}
	a.dlg.Result = ""
	a.labelDone()
	if a.alarms[0].Event.Summary != "" {
		t.Fatalf("an empty commit must clear the label, got %q",
			a.alarms[0].Event.Summary)
	}
	// The cancelled answer leaves the row alone.
	a.openLabelPrompt()
	a.dlg.Result = "cancel"
	a.labelDone()
	if a.alarms[0].Event.Summary != "" || a.dlg != nil {
		t.Fatalf("cancel must abandon the edit, summary=%q", a.alarms[0].Event.Summary)
	}
}

// TestFiredToastLabel: a fired alarm's toast speaks the row's label;
// unlabeled rows and the timer keep the bare "<id> done".
func TestFiredToastLabel(t *testing.T) {
	a := &app{alarms: []Alarm{
		{HHMM: 645, Event: ical.Event{Summary: "Wake up"}},
		{HHMM: 2359},
	}}
	if got := a.firedToast("alarm0"); got != "alarm0 Wake up done" {
		t.Fatalf("labeled toast = %q", got)
	}
	if got := a.firedToast("alarm1"); got != "alarm1 done" {
		t.Fatalf("unlabeled toast = %q", got)
	}
	if got := a.firedToast("timer"); got != "timer done" {
		t.Fatalf("timer toast = %q", got)
	}
	if got := a.firedToast("alarm9"); got != "alarm9 done" {
		t.Fatalf("out-of-range toast = %q", got)
	}
}
