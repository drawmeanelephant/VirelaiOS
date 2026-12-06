package ical

import (
	"strconv"
	"strings"
)

// values.go — the RFC 5545 value-type lexical inventory. This file is
// deliberately exhaustive about numeric and delimiter-bearing value shapes:
// DATE/TIME use fixed digit counts; INTEGER/FLOAT enforce their signed digit
// grammars; DURATION/PERIOD require nonempty digits in the ISO positions the
// RFC admits; UTC-OFFSET is exactly sign+hhmm[ss]; RECUR validates every
// numeric BY*/COUNT/INTERVAL production's arity even when the bounded event
// subset later refuses that rule part; REQUEST-STATUS validates its numeric
// statcode. Unknown x-name/iana-token VALUE types remain opaque at this layer
// (RFC 5545 forbids interpreting them), but every recognized standard type is
// lexically validated before an accept-skip property may be ignored.
//
// Leap second 60 remains the package's documented bounded-model refusal in
// DATE-TIME and TIME: the store cannot represent the leap instant, so the
// value is malformed here rather than aliased to another minute.

type propertyValueSpec struct {
	typ  string
	list bool
}

// propertyValueTypes covers the same named RFC 5545 property universe as
// classification.go plus the decoder's recognized extensions. The type is the
// property's default value type; an explicit VALUE parameter is validated in
// the type it names, while the property census still decides whether the
// property itself is preserved, skipped, or refused.
var propertyValueTypes = map[string]propertyValueSpec{
	"CALSCALE": {typ: "TEXT"}, "METHOD": {typ: "TEXT"}, "PRODID": {typ: "TEXT"}, "VERSION": {typ: "TEXT"},
	"ATTACH": {typ: "URI"}, "ATTENDEE": {typ: "CAL-ADDRESS"}, "CATEGORIES": {typ: "TEXT", list: true},
	"CLASS": {typ: "TEXT"}, "COMMENT": {typ: "TEXT"}, "CONTACT": {typ: "TEXT"},
	"CREATED": {typ: "DATE-TIME"}, "DESCRIPTION": {typ: "TEXT"}, "DTSTAMP": {typ: "DATE-TIME"},
	"DTSTART": {typ: "DATE-TIME"}, "DTEND": {typ: "DATE-TIME"}, "DURATION": {typ: "DURATION"},
	"EXDATE": {typ: "DATE-TIME", list: true}, "GEO": {typ: "FLOAT"}, "LAST-MODIFIED": {typ: "DATE-TIME"},
	"LOCATION": {typ: "TEXT"}, "ORGANIZER": {typ: "CAL-ADDRESS"}, "PRIORITY": {typ: "INTEGER"},
	"RDATE": {typ: "DATE-TIME", list: true}, "RECURRENCE-ID": {typ: "DATE-TIME"}, "RELATED-TO": {typ: "TEXT"},
	"REQUEST-STATUS": {typ: "TEXT"}, "RESOURCES": {typ: "TEXT", list: true}, "SEQUENCE": {typ: "INTEGER"},
	"STATUS": {typ: "TEXT"}, "SUMMARY": {typ: "TEXT"}, "TRANSP": {typ: "TEXT"}, "UID": {typ: "TEXT"},
	"URL": {typ: "URI"}, "RRULE": {typ: "RECUR"},
	"PERCENT-COMPLETE": {typ: "INTEGER"}, "COMPLETED": {typ: "DATE-TIME"}, "DUE": {typ: "DATE-TIME"},
	"FREEBUSY": {typ: "PERIOD", list: true}, "TZID": {typ: "TEXT"}, "TZNAME": {typ: "TEXT"},
	"TZOFFSETFROM": {typ: "UTC-OFFSET"}, "TZOFFSETTO": {typ: "UTC-OFFSET"}, "TZURL": {typ: "URI"},
	"ACTION": {typ: "TEXT"}, "REPEAT": {typ: "INTEGER"}, "TRIGGER": {typ: "DURATION"},
	"EXRULE":        {typ: "RECUR"},
	"X-VIRELAI-OFF": {typ: "BOOLEAN"}, "X-VIRELAI-NEXT": {typ: "INTEGER"}, "X-VIRELAI-HHMM": {typ: "INTEGER"},
}

// validPropertyValueLexically validates the value-type lexical shape of a
// recognized property. It is not the component grammar: parameter
// admissibility, cardinality, and occurrence semantics remain in ical.go and
// classification.go. Structured GEO and REQUEST-STATUS values keep their
// fixed shapes; because neither property grammar admits valuetypeparam, a
// VALUE parameter is malformed there just as it is on the other scalar types.
func validPropertyValueLexically(name string, params []parameter, value string) bool {
	spec, known := propertyValueTypes[name]
	if !known {
		return true
	}
	typ := spec.typ
	if vt, present, duplicate := valueParameter(params); present {
		if duplicate || vt == "" || !tokenASCII(vt) || !valueTypeAdmitted(name, vt) {
			return false
		}
		typ = vt
	}
	if hasEncodingParameter(params) {
		if name != "ATTACH" || typ != "BINARY" || !validInlineBinaryParameters(params) {
			return false
		}
	} else if typ == "BINARY" {
		return false
	}
	if name == "TRIGGER" && typ == "DATE-TIME" && hasNamedParameter(params, "RELATED") {
		return false
	}
	if name == "GEO" {
		parts := strings.Split(value, ";")
		if len(parts) != 2 || !validFloat(parts[0]) || !validFloat(parts[1]) {
			return false
		}
		lat, _ := strconv.ParseFloat(parts[0], 64)
		lon, _ := strconv.ParseFloat(parts[1], 64)
		return lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180
	}
	if name == "REQUEST-STATUS" {
		return validRequestStatus(value)
	}
	if !validTypedValues(typ, value, spec.list, name) {
		return false
	}
	tzidAdmitted := false
	if grammar, ok := propertyParameterGrammars[name]; ok {
		_, tzidAdmitted = grammar.standard["TZID"]
	}
	if tzidAdmitted && hasNamedParameter(params, "TZID") && (typ == "DATE" || typedValuesUseUTC(typ, value, spec.list)) {
		return false
	}
	return true
}

// typedValuesUseUTC reports whether any DATE-TIME/TIME value carries the UTC
// designator. RFC 5545 forbids TZID on DATE values and on DATE-TIME/TIME
// properties whose values are already specified in UTC; the check is
// value-shape coherence rather than timezone interpretation.
func typedValuesUseUTC(typ, value string, list bool) bool {
	values := []string{value}
	if list {
		values = strings.Split(value, ",")
	}
	for _, item := range values {
		switch typ {
		case "DATE-TIME", "TIME":
			if strings.HasSuffix(item, "Z") {
				return true
			}
		}
	}
	return false
}

// valueTypeAdmitted is the complete standard-property VALUE admission set.
// RFC 5545 property grammars admit valuetypeparam only on the date/time
// recurrence stamps, RDATE, TRIGGER, and ATTACH's inline-binary branch. The
// generic iana-prop/x-prop productions do admit it, but those properties are
// outside the named standard census and are refused before interpretation.
func valueTypeAdmitted(name, typ string) bool {
	switch name {
	case "DTSTART", "DTEND", "EXDATE", "RECURRENCE-ID", "DUE":
		return typ == "DATE-TIME" || typ == "DATE"
	case "RDATE":
		return typ == "DATE-TIME" || typ == "DATE" || typ == "PERIOD"
	case "TRIGGER":
		return typ == "DURATION" || typ == "DATE-TIME"
	case "ATTACH":
		return typ == "BINARY"
	}
	return false
}

func hasNamedParameter(params []parameter, name string) bool {
	for _, p := range params {
		if p.name == name {
			return true
		}
	}
	return false
}

func hasEncodingParameter(params []parameter) bool {
	for _, p := range params {
		if p.name == "ENCODING" {
			return true
		}
	}
	return false
}

// validInlineBinaryParameters enforces ATTACH's contiguous binary parameter
// sequence: ENCODING=BASE64 immediately followed by VALUE=BINARY, after any
// FMTTYPE/other parameters and before the colon.
func validInlineBinaryParameters(params []parameter) bool {
	if len(params) < 2 {
		return false
	}
	enc := params[len(params)-2]
	val := params[len(params)-1]
	if enc.name != "ENCODING" || val.name != "VALUE" {
		return false
	}
	if len(enc.values) != 1 || enc.values[0].quoted || !asciiEqualFold(enc.values[0].text, "BASE64") {
		return false
	}
	for _, p := range params[:len(params)-2] {
		if p.name == "ENCODING" || p.name == "VALUE" {
			return false
		}
	}
	return true
}

func validTypedValues(typ, value string, list bool, name string) bool {
	values := []string{value}
	if list {
		if typ == "TEXT" {
			values = splitEscapedList(value)
		} else {
			values = strings.Split(value, ",")
		}
	}
	for _, v := range values {
		if !validTypedValue(typ, v, name) {
			return false
		}
	}
	return true
}

func validTypedValue(typ, value, name string) bool {
	switch typ {
	case "TEXT":
		switch name {
		case "CLASS":
			return tokenASCII(value)
		case "TRANSP":
			return asciiEqualFold(value, "OPAQUE") || asciiEqualFold(value, "TRANSPARENT")
		case "ACTION":
			// actionvalue is AUDIO/DISPLAY/EMAIL or any iana-token/x-name;
			// the union of those extensions is exactly the token alphabet.
			return tokenASCII(value)
		case "METHOD":
			return tokenASCII(value)
		}
		return validText(value, name == "CATEGORIES" || name == "RESOURCES")
	case "URI", "CAL-ADDRESS":
		return validURI(value)
	case "BINARY":
		return validBase64(value)
	case "BOOLEAN":
		return asciiEqualFold(value, "TRUE") || asciiEqualFold(value, "FALSE")
	case "DATE":
		_, why := dateStamp(value)
		return why == ""
	case "DATE-TIME":
		if _, why := dateTimeStamp(value); why != "" {
			return false
		}
		switch name {
		case "CREATED", "DTSTAMP", "LAST-MODIFIED", "COMPLETED", "TRIGGER":
			return strings.HasSuffix(value, "Z")
		}
		return true
	case "TIME":
		return validTime(value)
	case "DURATION":
		return validDuration(value)
	case "PERIOD":
		if !validPeriod(value) {
			return false
		}
		return name != "FREEBUSY" || validUTCPeriod(value)
	case "RECUR":
		return validRecur(value)
	case "UTC-OFFSET":
		return validUTCOffset(value)
	case "INTEGER":
		if !validInteger(value, -2147483648, 2147483647) {
			return false
		}
		switch name {
		case "PRIORITY":
			return validInteger(value, 0, 9)
		case "PERCENT-COMPLETE":
			return validInteger(value, 0, 100)
		case "SEQUENCE", "REPEAT", "X-VIRELAI-NEXT", "X-VIRELAI-HHMM":
			return validInteger(value, 0, 2147483647)
		}
		return true
	case "FLOAT":
		return validFloat(value)
	default:
		// Unknown x-name/iana-token value types are opaque by RFC 5545.
		return true
	}
}

func splitEscapedList(s string) []string { return splitEscaped(s, ',') }

func splitEscaped(s string, sep byte) []string {
	var out []string
	start := 0
	for i := 0; i < len(s); i++ {
		if s[i] == '\\' {
			i++
			continue
		}
		if s[i] == sep {
			out = append(out, s[start:i])
			start = i + 1
		}
	}
	return append(out, s[start:])
}

// validText enforces the TEXT character/escape lexical grammar. Raw comma is
// accepted only where the property is list-valued and the comma is therefore
// a separator; raw semicolon and every non-RFC backslash escape refuse.
func validText(s string, list bool) bool {
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch c {
		case '\\':
			i++
			if i >= len(s) {
				return false
			}
			switch s[i] {
			case '\\', ';', ',', 'n', 'N':
			default:
				return false
			}
		case ';':
			return false
		case ',':
			if !list {
				return false
			}
		}
	}
	return true
}

func validInteger(s string, min, max int64) bool {
	if s == "" {
		return false
	}
	neg := false
	if s[0] == '+' || s[0] == '-' {
		neg = s[0] == '-'
		s = s[1:]
	}
	if !digits(s) {
		return false
	}
	var v int64
	for i := 0; i < len(s); i++ {
		d := int64(s[i] - '0')
		if v > (2147483648-d)/10 {
			return false
		}
		v = v*10 + d
	}
	if neg {
		v = -v
	}
	return v >= min && v <= max
}

func validFloat(s string) bool {
	if s == "" {
		return false
	}
	if s[0] == '+' || s[0] == '-' {
		s = s[1:]
	}
	parts := strings.Split(s, ".")
	return (len(parts) == 1 && digits(parts[0])) ||
		(len(parts) == 2 && digits(parts[0]) && digits(parts[1]))
}

func validTime(v string) bool {
	utc := strings.HasSuffix(v, "Z")
	if utc {
		v = v[:len(v)-1]
	}
	if len(v) != 6 || !digits(v) {
		return false
	}
	h, _ := ndigits(v[0:2], 2)
	mi, _ := ndigits(v[2:4], 2)
	s, _ := ndigits(v[4:6], 2)
	return h <= 23 && mi <= 59 && s <= 59
}

func scanDigits(s string, i int) (int, bool) {
	start := i
	for i < len(s) && s[i] >= '0' && s[i] <= '9' {
		i++
	}
	return i, i > start
}

func validDuration(v string) bool {
	if v == "" {
		return false
	}
	if v[0] == '+' || v[0] == '-' {
		v = v[1:]
	}
	if len(v) < 2 || v[0] != 'P' {
		return false
	}
	v = v[1:]
	if strings.Count(v, "T") > 1 {
		return false
	}
	date, time, hasTime := strings.Cut(v, "T")
	if date != "" {
		i, ok := scanDigits(date, 0)
		if !ok || i != len(date)-1 || date[i] != 'D' {
			// The alternative whole-week production has no T part.
			if hasTime || i != len(date)-1 || date[i] != 'W' {
				return false
			}
		}
	} else if !hasTime {
		i, ok := scanDigits(v, 0)
		return ok && i == len(v)-1 && (v[i] == 'D' || v[i] == 'W')
	}
	if !hasTime {
		return true
	}
	if time == "" {
		return false
	}
	i, ok := scanDigits(time, 0)
	if !ok || i >= len(time) {
		return false
	}
	switch time[i] {
	case 'H':
		i++
		j, digitsOK := scanDigits(time, i)
		if j < len(time) && time[j] == 'M' {
			if !digitsOK {
				return false
			}
			i = j + 1
			j, digitsOK = scanDigits(time, i)
			if j < len(time) && time[j] == 'S' {
				return digitsOK && j+1 == len(time)
			}
			return i == len(time)
		}
		return i == len(time)
	case 'M':
		i++
		j, digitsOK := scanDigits(time, i)
		if j < len(time) && time[j] == 'S' {
			return digitsOK && j+1 == len(time)
		}
		return i == len(time)
	case 'S':
		return i+1 == len(time)
	}
	return false
}

func validPeriod(v string) bool {
	start, end, ok := strings.Cut(v, "/")
	if !ok || start == "" || end == "" {
		return false
	}
	st, why := dateTimeStamp(start)
	if why != "" {
		return false
	}
	if en, why := dateTimeStamp(end); why == "" {
		// A period has no zone parameter of its own.  UTC and floating
		// endpoints are only ordered inside one coherent value domain;
		// mixing them is not a comparable bounded shape.
		return st.UTC == en.UTC && en.Wall > st.Wall
	}
	return validDuration(end) && positiveDuration(end)
}

func validUTCPeriod(v string) bool {
	start, end, ok := strings.Cut(v, "/")
	if !ok || !strings.HasSuffix(start, "Z") {
		return false
	}
	if _, why := dateTimeStamp(end); why == "" {
		return strings.HasSuffix(end, "Z")
	}
	return validDuration(end)
}

// positiveDuration implements PERIOD's positive-duration requirement.
// Zero is a valid DURATION spelling but not a positive period length.
func positiveDuration(v string) bool {
	if strings.HasPrefix(v, "-") {
		return false
	}
	for i := 0; i < len(v); i++ {
		if v[i] >= '1' && v[i] <= '9' {
			return true
		}
	}
	return false
}

func validUTCOffset(v string) bool {
	if len(v) != 5 && len(v) != 7 || (v[0] != '+' && v[0] != '-') || !digits(v[1:]) {
		return false
	}
	h, _ := ndigits(v[1:3], 2)
	mi, _ := ndigits(v[3:5], 2)
	sec := 0
	if len(v) == 7 {
		sec, _ = ndigits(v[5:7], 2)
	}
	if h > 23 || mi > 59 || sec > 59 {
		return false
	}
	return v[0] != '-' || h != 0 || mi != 0 || sec != 0
}

func validRecur(value string) bool {
	if value == "" {
		return false
	}
	seen := map[string]bool{}
	freq := false
	for _, part := range strings.Split(value, ";") {
		k, v, ok := strings.Cut(part, "=")
		if !ok || k == "" || v == "" {
			return false
		}
		k = asciiUpper(k)
		if seen[k] {
			return false
		}
		seen[k] = true
		switch k {
		case "FREQ":
			freq = true
			switch asciiUpper(v) {
			case "SECONDLY", "MINUTELY", "HOURLY", "DAILY", "WEEKLY", "MONTHLY", "YEARLY":
			default:
				return false
			}
		case "COUNT", "INTERVAL":
			if !digits(v) {
				return false
			}
		case "UNTIL":
			if _, why := recurStamp(v); why != "" {
				return false
			}
		case "BYSECOND":
			if !validUnsignedNumList(v, 2, 0, 60) {
				return false
			}
		case "BYMINUTE":
			if !validUnsignedNumList(v, 2, 0, 59) {
				return false
			}
		case "BYHOUR":
			if !validUnsignedNumList(v, 2, 0, 23) {
				return false
			}
		case "BYDAY":
			if !validWeekdayNumList(v) {
				return false
			}
		case "BYMONTHDAY":
			if !validSignedNumList(v, 2, 1, 31) {
				return false
			}
		case "BYYEARDAY", "BYSETPOS":
			if !validSignedNumList(v, 3, 1, 366) {
				return false
			}
		case "BYWEEKNO":
			if !validSignedNumList(v, 2, 1, 53) {
				return false
			}
		case "BYMONTH":
			if !validUnsignedNumList(v, 2, 1, 12) {
				return false
			}
		case "WKST":
			if !validWeekday(v) {
				return false
			}
		default:
			return false
		}
	}
	return freq && !(seen["COUNT"] && seen["UNTIL"])
}

func validUnsignedNumList(v string, width int, min, max uint64) bool {
	for _, tok := range strings.Split(v, ",") {
		n, ok := parseUint(tok)
		if !ok || len(tok) > width || n < min || n > max {
			return false
		}
	}
	return true
}

func validSignedNumList(v string, width int, min, max uint64) bool {
	for _, tok := range strings.Split(v, ",") {
		if strings.HasPrefix(tok, "+") || strings.HasPrefix(tok, "-") {
			tok = tok[1:]
		}
		if !validUnsignedNumList(tok, width, min, max) {
			return false
		}
	}
	return true
}

func validWeekday(v string) bool {
	for _, day := range weekdayNames {
		if asciiEqualFold(v, day) {
			return true
		}
	}
	return false
}

func validWeekdayNumList(v string) bool {
	for _, tok := range strings.Split(v, ",") {
		if len(tok) < 2 || !validWeekday(tok[len(tok)-2:]) {
			return false
		}
		prefix := tok[:len(tok)-2]
		if prefix == "" {
			continue
		}
		if strings.HasPrefix(prefix, "+") || strings.HasPrefix(prefix, "-") {
			prefix = prefix[1:]
		}
		if !validUnsignedNumList(prefix, 2, 1, 53) {
			return false
		}
	}
	return true
}

func validRequestStatus(v string) bool {
	parts := splitEscaped(v, ';')
	if len(parts) < 2 || len(parts) > 3 {
		return false
	}
	code := strings.Split(parts[0], ".")
	if len(code) < 2 || len(code) > 3 {
		return false
	}
	for _, n := range code {
		if !digits(n) {
			return false
		}
	}
	for _, text := range parts[1:] {
		if !validText(text, false) {
			return false
		}
	}
	return true
}

func validBase64(s string) bool {
	if len(s)%4 != 0 {
		return false
	}
	pad := 0
	for i := 0; i < len(s); i++ {
		c := s[i]
		valid := c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '+' || c == '/'
		if c == '=' {
			pad++
			valid = pad <= 2 && i >= len(s)-2
		} else if pad != 0 {
			return false
		}
		if !valid {
			return false
		}
	}
	return true
}

func validURI(s string) bool {
	if s == "" || s[0] < 'A' || s[0] > 'Z' && s[0] < 'a' || s[0] > 'z' {
		return false
	}
	colon := -1
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c == ':' {
			colon = i
			break
		}
		if !(c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '+' || c == '-' || c == '.') {
			return false
		}
	}
	if colon <= 0 {
		return false
	}
	for i := colon + 1; i < len(s); i++ {
		c := s[i]
		if c == '%' {
			if i+2 >= len(s) || !hexDigit(s[i+1]) || !hexDigit(s[i+2]) {
				return false
			}
			i += 2
			continue
		}
		if c >= 0x80 || c <= 0x20 || strings.ContainsRune("\"<>\\^`{|}", rune(c)) {
			return false
		}
	}
	return true
}

func hexDigit(c byte) bool {
	return c >= '0' && c <= '9' || c >= 'A' && c <= 'F' || c >= 'a' && c <= 'f'
}
