package ical

import "strings"

// inventory.go — the mechanically extracted RFC 5545 section-3 production
// census.  The extraction oracle is the RFC text scanned for indented ABNF
// production starts inside §3; page furniture plays no part,
// and the one prose equation hit is excluded because its RHS ends in a full
// stop.  That pass yields 252 unique productions (see the ordered tokens
// below).  The table is deliberately not a recalled sample: every extracted
// production is classified exactly once as enforced, refused, or
// deliberately relaxed.  "Relaxed" is used only where the bytes are outside
// the bounded interpretation domain or inside a component/property skipped
// whole; scalar value lexemes are still validated before any standard value
// may be skipped.

type productionDecision uint8

const (
	productionEnforced productionDecision = iota
	productionRefused
	productionRelaxed
)

type productionConstraint struct {
	name     string
	section  string
	decision productionDecision
	basis    string
}

// rfc5545Section3Productions is the extraction output in RFC first-use
// order, encoded as section:name tokens to keep the census diffable.
const rfc5545Section3Productions = `
3.1:contentline 3.1:name 3.1:iana-token 3.1:x-name 3.1:vendorid 3.1:param 3.1:param-name 3.1:param-value 3.1:paramtext 3.1:value 3.1:quoted-string 3.1:QSAFE-CHAR 3.1:SAFE-CHAR 3.1:VALUE-CHAR 3.1:NON-US-ASCII 3.1:CONTROL 3.2:icalparameter 3.2:other-param 3.2:iana-param 3.2:x-param 3.2.1:altrepparam 3.2.2:cnparam 3.2.3:cutypeparam 3.2.4:delfromparam 3.2.5:deltoparam 3.2.6:dirparam 3.2.7:encodingparam 3.2.8:fmttypeparam 3.2.9:fbtypeparam 3.2.10:languageparam 3.2.10:language 3.2.11:memberparam 3.2.12:partstatparam 3.2.12:partstat-event 3.2.12:partstat-todo 3.2.12:partstat-jour 3.2.13:rangeparam 3.2.14:trigrelparam 3.2.15:reltypeparam 3.2.16:roleparam 3.2.17:rsvpparam 3.2.18:sentbyparam 3.2.19:tzidparam 3.2.19:tzidprefix 3.2.20:valuetypeparam 3.2.20:valuetype 3.3.1:binary 3.3.1:b-end 3.3.1:b-char 3.3.2:boolean 3.3.3:cal-address 3.3.4:date 3.3.4:date-value 3.3.4:date-fullyear 3.3.4:date-month 3.3.4:date-mday 3.3.5:date-time 3.3.6:dur-value 3.3.6:dur-date 3.3.6:dur-time 3.3.6:dur-week 3.3.6:dur-hour 3.3.6:dur-minute 3.3.6:dur-second 3.3.6:dur-day 3.3.7:float 3.3.8:integer 3.3.9:period 3.3.9:period-explicit 3.3.9:period-start 3.3.10:recur 3.3.10:recur-rule-part 3.3.10:freq 3.3.10:enddate 3.3.10:byseclist 3.3.10:seconds 3.3.10:byminlist 3.3.10:minutes 3.3.10:byhrlist 3.3.10:hour 3.3.10:bywdaylist 3.3.10:weekdaynum 3.3.10:plus 3.3.10:minus 3.3.10:ordwk 3.3.10:weekday 3.3.10:bymodaylist 3.3.10:monthdaynum 3.3.10:ordmoday 3.3.10:byyrdaylist 3.3.10:yeardaynum 3.3.10:ordyrday 3.3.10:bywknolist 3.3.10:weeknum 3.3.10:bymolist 3.3.10:monthnum 3.3.10:bysplist 3.3.10:setposday 3.3.11:text 3.3.11:ESCAPED-CHAR 3.3.11:TSAFE-CHAR 3.3.12:time 3.3.12:time-hour 3.3.12:time-minute 3.3.12:time-second 3.3.12:time-utc 3.3.13:uri 3.3.14:utc-offset 3.3.14:time-numzone 3.4:icalstream 3.4:icalobject 3.6:icalbody 3.6:calprops 3.6:component 3.6:iana-comp 3.6:x-comp 3.6.1:eventc 3.6.1:eventprop 3.6.2:todoc 3.6.2:todoprop 3.6.3:journalc 3.6.3:jourprop 3.6.4:freebusyc 3.6.4:fbprop 3.6.5:timezonec 3.6.5:standardc 3.6.5:daylightc 3.6.5:tzprop 3.6.6:alarmc 3.6.6:audioprop 3.6.6:dispprop 3.6.6:emailprop 3.7.1:calscale 3.7.1:calparam 3.7.1:calvalue 3.7.2:method 3.7.2:metparam 3.7.2:metvalue 3.7.3:prodid 3.7.3:pidparam 3.7.3:pidvalue 3.7.4:version 3.7.4:verparam 3.7.4:vervalue 3.7.4:minver 3.7.4:maxver 3.8.1.1:attach 3.8.1.1:attachparam 3.8.1.2:categories 3.8.1.2:catparam 3.8.1.3:class 3.8.1.3:classparam 3.8.1.3:classvalue 3.8.1.4:comment 3.8.1.4:commparam 3.8.1.5:description 3.8.1.5:descparam 3.8.1.6:geo 3.8.1.6:geoparam 3.8.1.6:geovalue 3.8.1.7:location 3.8.1.7:locparam 3.8.1.8:percent 3.8.1.8:pctparam 3.8.1.9:priority 3.8.1.9:prioparam 3.8.1.9:priovalue 3.8.1.10:resources 3.8.1.10:resrcparam 3.8.1.11:status 3.8.1.11:statparam 3.8.1.11:statvalue 3.8.1.11:statvalue-event 3.8.1.11:statvalue-todo 3.8.1.11:statvalue-jour 3.8.1.12:summary 3.8.1.12:summparam 3.8.2.1:completed 3.8.2.1:compparam 3.8.2.2:dtend 3.8.2.2:dtendparam 3.8.2.2:dtendval 3.8.2.3:due 3.8.2.3:dueparam 3.8.2.3:dueval 3.8.2.4:dtstart 3.8.2.4:dtstparam 3.8.2.4:dtstval 3.8.2.5:duration 3.8.2.5:durparam 3.8.2.6:freebusy 3.8.2.6:fbparam 3.8.2.6:fbvalue 3.8.2.7:transp 3.8.2.7:transparam 3.8.2.7:transvalue 3.8.3.1:tzid 3.8.3.1:tzidpropparam 3.8.3.2:tzname 3.8.3.2:tznparam 3.8.3.3:tzoffsetfrom 3.8.3.3:frmparam 3.8.3.4:tzoffsetto 3.8.3.4:toparam 3.8.3.5:tzurl 3.8.3.5:tzurlparam 3.8.4.1:attendee 3.8.4.1:attparam 3.8.4.2:contact 3.8.4.2:contparam 3.8.4.3:organizer 3.8.4.3:orgparam 3.8.4.4:recurid 3.8.4.4:ridparam 3.8.4.4:ridval 3.8.4.5:related 3.8.4.5:relparam 3.8.4.6:url 3.8.4.6:urlparam 3.8.4.7:uid 3.8.4.7:uidparam 3.8.5.1:exdate 3.8.5.1:exdtparam 3.8.5.1:exdtval 3.8.5.2:rdate 3.8.5.2:rdtparam 3.8.5.2:rdtval 3.8.5.3:rrule 3.8.5.3:rrulparam 3.8.6.1:action 3.8.6.1:actionparam 3.8.6.1:actionvalue 3.8.6.2:repeat 3.8.6.2:repparam 3.8.6.3:trigger 3.8.6.3:trigrel 3.8.6.3:trigabs 3.8.7.1:created 3.8.7.1:creaparam 3.8.7.2:dtstamp 3.8.7.2:stmparam 3.8.7.3:last-mod 3.8.7.3:lstparam 3.8.7.4:seq 3.8.7.4:seqparam 3.8.8.1:iana-prop 3.8.8.2:x-prop 3.8.8.3:rstatus 3.8.8.3:rstatparam 3.8.8.3:statcode 3.8.8.3:statdesc 3.8.8.3:extdata
`

func classifyRFC5545Production(name, section string) productionConstraint {
	basis := ""
	decision := productionRelaxed
	switch name {
	case "contentline", "name", "iana-token", "x-name", "vendorid", "param", "param-name", "param-value", "paramtext", "value", "quoted-string", "CONTROL", "NON-US-ASCII", "QSAFE-CHAR", "SAFE-CHAR", "VALUE-CHAR", "ESCAPED-CHAR", "TSAFE-CHAR":
		decision, basis = productionEnforced, "strict CRLF/folding/content-line and generic parameter lexicon"
	case "icalstream", "icalobject", "icalbody", "component", "eventc":
		decision, basis = productionEnforced, "VCALENDAR/VEVENT nesting, wrapper closure, and bounded event structure"
	case "calprops":
		decision, basis = productionRelaxed, "VERSION cardinality/value and CALSCALE cardinality/value are enforced because they change interpretation, METHOD is refused as scheduling semantics, and PRODID is lexically validated while its presence/cardinality remain occurrence-neutral metadata outside the bounded enforcement model"
	case "x-comp":
		decision, basis = productionRelaxed, "top-level X components are structurally bounded; known content properties use the centralized property-parameter registry and unknown x/iana content lines use the generic extension icalparameter grammar, while the production's content cardinality and extension semantics remain outside the bounded interpretation model"
	case "method", "metparam", "metvalue":
		decision, basis = productionRefused, "METHOD is iTIP scheduling semantics, outside the snapshot store"
	case "iana-comp":
		decision, basis = productionRefused, "unknown component semantics cannot be proven neutral"
	case "iana-prop":
		decision, basis = productionRelaxed, "the generic extension production is lexically enforced; in interpreted VEVENT scope unknown IANA properties are refused, while inside components skipped whole they remain uninterpreted content whose generic icalparameter repetition and per-occurrence standard-parameter shapes are enforced; extension values remain opaque even when a declared VALUE type is present"
	case "x-prop":
		decision, basis = productionRelaxed, "the generic extension production is lexically enforced; in interpreted VEVENT scope the store's X-VIRELAI subset is accept-preserve and every other X name is refused, while unknown extension lines inside components skipped whole remain uninterpreted content whose generic icalparameter repetition and per-occurrence standard-parameter shapes are enforced; extension values remain opaque even when a declared VALUE type is present"
	case "duration", "durparam", "rdate", "rdtparam", "rdtval", "recurid", "ridparam", "ridval":
		decision, basis = productionRefused, "occurrence-shaping forms outside the bounded recurrence subset receive named VEVENT refusals"
	case "dtstart", "dtstparam", "dtstval", "dtend", "dtendparam", "dtendval", "exdate", "exdtparam", "exdtval", "rrule", "rrulparam", "summary", "summparam":
		decision, basis = productionEnforced, "accept-preserve VEVENT property: value grammar, registry-enforced exact parameter admission/cardinality, and cross-property coherence"
	case "calscale", "calparam", "calvalue", "version", "verparam", "vervalue", "minver", "maxver", "prodid", "pidparam", "pidvalue":
		decision, basis = productionEnforced, "calendar-object version/scale are exact, parameter admission is registry-enforced, and PRODID TEXT is lexically validated before being skipped"
	case "encodingparam", "valuetypeparam", "valuetype", "tzidparam", "tzidprefix":
		decision, basis = productionEnforced, "interpretation-changing VALUE/ENCODING/TZID parameters are validated and admitted only by property grammar"
	case "binary", "b-end", "b-char", "boolean", "date", "date-value", "date-fullyear", "date-month", "date-mday", "date-time", "dur-value", "dur-date", "dur-time", "dur-week", "dur-hour", "dur-minute", "dur-second", "dur-day", "float", "integer", "period", "period-explicit", "period-start", "recur", "recur-rule-part", "freq", "enddate", "byseclist", "seconds", "byminlist", "minutes", "byhrlist", "hour", "bywdaylist", "weekdaynum", "plus", "minus", "ordwk", "weekday", "bymodaylist", "monthdaynum", "ordmoday", "byyrdaylist", "yeardaynum", "ordyrday", "bywknolist", "weeknum", "bymolist", "monthnum", "bysplist", "setposday", "text", "time", "time-hour", "time-minute", "time-second", "time-utc", "utc-offset", "time-numzone":
		decision, basis = productionEnforced, "scalar value lexicon; leap second 60 is a documented bounded-model refusal and mixed floating/UTC PERIOD endpoints are refused as incomparable"
	case "uri", "cal-address":
		decision, basis = productionRelaxed, "URI validation is deliberately limited to the opaque scheme/control/percent/delimiter boundary; values are skipped and never dereferenced or interpreted"
	default:
		switch {
		case section == "3.6.1" || section == "3.6":
			basis = "VEVENT structure is enforced; nested VALARM semantics are skipped whole"
		case len(section) >= 3 && section[:3] == "3.2":
			basis = "property-parameter admission and singleton cardinality are enforced through the centralized registry; enumerated semantics not affecting the bounded interpretation remain deliberately relaxed, while generic SAFE-CHAR/QSAFE-CHAR shape is enforced"
		case len(section) >= 3 && section[:3] == "3.6":
			basis = "non-VEVENT component is skipped whole after structure and scalar lexical validation"
		case len(section) >= 3 && section[:3] == "3.8":
			basis = "occurrence-neutral or non-VEVENT property is not interpreted; its named scalar value shape is validated, parameter admission/cardinality is enforced through the centralized registry, and remaining component-specific semantic specialization is deliberately relaxed"
		default:
			basis = "outside the bounded interpretation domain"
		}
	}
	return productionConstraint{name: name, section: section, decision: decision, basis: basis}
}

// rfc5545Inventory enumerates every extracted production exactly once.
func rfc5545Inventory() []productionConstraint {
	fields := strings.Fields(rfc5545Section3Productions)
	out := make([]productionConstraint, 0, len(fields))
	for _, field := range fields {
		section, name, ok := strings.Cut(field, ":")
		if !ok {
			panic("malformed RFC 5545 inventory token")
		}
		out = append(out, classifyRFC5545Production(name, section))
	}
	return out
}

type coherenceConstraint struct {
	name     string
	decision productionDecision
	basis    string
}

// rfc5545CoherenceInventory is the closed cross-property constraint set in
// RFC 5545 §3.8 that can change the bounded event model.  It is deliberately
// exhaustive rather than sampled.
var rfc5545CoherenceInventory = []coherenceConstraint{
	{"DTSTART/DTEND value type and ordering", productionEnforced, "same DATE/DATE-TIME type, floating iff floating, and DTEND strictly later in the coherent temporal domain"},
	{"DTSTART/DTEND/DURATION end-shape exclusion", productionRefused, "DURATION is outside the bounded end model and refuses even when DTEND is present or absent"},
	{"RRULE UNTIL/DTSTART coherence", productionEnforced, "UNTIL matches the DATE/DATE-TIME type; floating DTSTART requires floating UNTIL and anchored DTSTART requires UTC UNTIL; COUNT and UNTIL never coexist"},
	{"EXDATE/DTSTART type coherence", productionEnforced, "DATE exceptions only for DATE starts, DATE-TIME exceptions only for DATE-TIME starts, canonicalized in the instant domain"},
	{"RDATE recurrence inclusion", productionRefused, "RDATE is outside the bounded recurrence subset and receives the named rdate refusal"},
	{"SEQUENCE revision range", productionEnforced, "nonnegative signed 32-bit INTEGER lexicon before occurrence-neutral skip"},
	{"DTSTART synchronization with RRULE", productionEnforced, "the bounded decoder refuses unsynchronized rules because the RFC leaves that recurrence set undefined"},
}
