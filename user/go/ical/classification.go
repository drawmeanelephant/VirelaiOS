package ical

// classification.go — the decoder's explicit RFC 5545 property census.
//
// The reasoning test is semantic: if dropping a property can change which
// occurrences exist, when those occurrences fire in this store, or what the
// whole stream means, the bounded decoder must either preserve the property
// in its model or refuse the event/stream by name. If none of those can
// change in a METHOD-less Gregorian calendar snapshot, the property is
// accepted and skipped as foreign metadata. Unknown IANA/X properties are
// refused rather than sampled or silently dropped: their neutrality cannot
// be proven by the census. iTIP is outside this card, so every METHOD is a
// stream-level refusal even though the property itself is standard.
//
// This is a semantic census, not conformance strictness for its own sake.
// UID, DTSTAMP and PRODID are required by RFC 5545 but occurrence-neutral,
// so their absence cannot change the events the bounded store computes.
// VERSION is different: its value selects the semantics required to read
// the object at all, so a missing, duplicate or non-2.0 VERSION refuses.
//
// Nested components have explicit scope decisions too. VALARM is skipped
// whole because this store's notification contract is the occurrence start;
// foreign reminder offsets are outside the card rather than half-imported.
// VTIMEZONE is skipped whole because the bounded TZID vocabulary is
// clockfmt's curated IANA names: a foreign component never redefines those
// names here, and names outside the vocabulary already refuse at the stamp.
// Those are deliberate scope boundaries, not claims that the components are
// occurrence-neutral in every calendar system.
//
// Cardinality is part of the same ambiguity rule for preserved properties:
// DTSTART, DTEND, SUMMARY, RRULE and the X-VIRELAI cursor fields may appear
// once; repeats refuse rather than letting the later value silently win.
// EXDATE is explicitly list-valued. Repeated skipped metadata is inert for
// the same reason one instance is inert: none of it enters the model.
//
// accept-preserve means the bounded model carries the occurrence-shaping or
// store-visible value (or, for VERSION/CALSCALE, preserves it as the fixed
// constraint under which the model is interpreted). accept-skip means the
// value is deliberately not round-tripped and never interpreted, so even a
// foreign VALUE parameter on it cannot change the occurrence set. STATUS is
// the one conditional skip: its value must remain the status grammar so
// CANCELLED can refuse. A property whose accepted grammar is conditional
// says so in reason; unsupported values use refusal.

type propertyDisposition uint8

const (
	propertyUnclassified propertyDisposition = iota
	propertyRefuse
	propertyAcceptSkip
	propertyAcceptPreserve
)

type propertySpec struct {
	calendar    bool
	event       bool
	disposition propertyDisposition
	refusal     string
	reason      string
}

// rfc5545Properties is the complete named property universe of RFC 5545:
// four calendar properties, the thirty properties grammatical in a VEVENT,
// and the twelve standard properties grammatical only in other components.
// TestRFC5545PropertyUniverseIsExplicitlyClassified pins those counts and
// names so this table cannot silently become a sample again.
var rfc5545Properties = map[string]propertySpec{
	// Calendar object properties (RFC 5545 §3.7).
	"CALSCALE": {calendar: true, disposition: propertyAcceptPreserve, reason: "the calendar scale selects the civil date domain; only the default GREGORIAN scale is the model's domain"},
	"METHOD":   {calendar: true, disposition: propertyRefuse, refusal: "method", reason: "a method makes the object an iTIP scheduling transaction rather than a calendar snapshot, which is outside the bounded store"},
	"PRODID":   {calendar: true, disposition: propertyAcceptSkip, reason: "the producing product's identity cannot change occurrence semantics or the snapshot meaning"},
	"VERSION":  {calendar: true, disposition: propertyAcceptPreserve, reason: "the version selects the object semantics; only 2.0 is interpreted and emitted"},

	// VEVENT properties the store preserves (RFC 5545 §3.6.1).
	"DTSTART": {event: true, disposition: propertyAcceptPreserve, refusal: "dtstart", reason: "the first occurrence and recurrence anchor"},
	"DTEND":   {event: true, disposition: propertyAcceptPreserve, refusal: "dtend", reason: "the event's end shape"},
	"SUMMARY": {event: true, disposition: propertyAcceptPreserve, reason: "the row text the store displays and round-trips"},
	"RRULE":   {event: true, disposition: propertyAcceptPreserve, refusal: "rrule", reason: "the inclusion recurrence; only the bounded DAILY/WEEKLY/MONTHLY grammar is accepted"},
	"EXDATE":  {event: true, disposition: propertyAcceptPreserve, refusal: "exdate", reason: "the exclusion set; malformed or over-bound values refuse"},

	// VEVENT properties whose correct shape is outside the bounded subset.
	"DURATION":      {event: true, disposition: propertyRefuse, refusal: "duration", reason: "an alternate end shape the model cannot preserve"},
	"RDATE":         {event: true, disposition: propertyRefuse, refusal: "rdate", reason: "adds occurrences to the recurrence set"},
	"RECURRENCE-ID": {event: true, disposition: propertyRefuse, refusal: "recurrence-id", reason: "selects an override instance and therefore changes event identity/existence semantics"},

	// Occurrence-neutral VEVENT metadata. These are accepted and skipped
	// only because METHOD is refused: in a snapshot they cannot change which
	// occurrences exist or when the store fires them.
	"ATTACH":         {event: true, disposition: propertyAcceptSkip, reason: "an associated document does not change the occurrence set"},
	"ATTENDEE":       {event: true, disposition: propertyAcceptSkip, reason: "participation metadata is inert in a non-METHOD snapshot"},
	"CATEGORIES":     {event: true, disposition: propertyAcceptSkip, reason: "classification metadata does not change the occurrence set"},
	"CLASS":          {event: true, disposition: propertyAcceptSkip, reason: "access classification does not change the occurrence set"},
	"COMMENT":        {event: true, disposition: propertyAcceptSkip, reason: "a comment does not change the occurrence set"},
	"CONTACT":        {event: true, disposition: propertyAcceptSkip, reason: "contact metadata does not change the occurrence set"},
	"CREATED":        {event: true, disposition: propertyAcceptSkip, reason: "creation time does not change the occurrence set"},
	"DESCRIPTION":    {event: true, disposition: propertyAcceptSkip, reason: "long description metadata does not change the occurrence set"},
	"DTSTAMP":        {event: true, disposition: propertyAcceptSkip, reason: "the revision timestamp does not change the occurrence set"},
	"GEO":            {event: true, disposition: propertyAcceptSkip, reason: "geographic metadata does not change the occurrence set"},
	"LAST-MODIFIED":  {event: true, disposition: propertyAcceptSkip, reason: "modification time does not change the occurrence set"},
	"LOCATION":       {event: true, disposition: propertyAcceptSkip, reason: "location metadata does not change the occurrence set"},
	"ORGANIZER":      {event: true, disposition: propertyAcceptSkip, reason: "organizer metadata is inert in a non-METHOD snapshot"},
	"PRIORITY":       {event: true, disposition: propertyAcceptSkip, reason: "priority metadata does not change the occurrence set"},
	"RELATED-TO":     {event: true, disposition: propertyAcceptSkip, reason: "relationship metadata does not change this event's occurrence set"},
	"REQUEST-STATUS": {event: true, disposition: propertyAcceptSkip, reason: "scheduling reply metadata is inert because METHOD streams are refused"},
	"RESOURCES":      {event: true, disposition: propertyAcceptSkip, reason: "resource metadata does not change the occurrence set"},
	"SEQUENCE":       {event: true, disposition: propertyAcceptSkip, reason: "revision sequence metadata is inert in a non-METHOD snapshot"},
	"STATUS":         {event: true, disposition: propertyAcceptSkip, refusal: "status", reason: "TENTATIVE and CONFIRMED are occurrence-neutral; CANCELLED and unknown values change or obscure event existence and refuse"},
	"TRANSP":         {event: true, disposition: propertyAcceptSkip, reason: "free/busy transparency does not change when occurrences exist"},
	"UID":            {event: true, disposition: propertyAcceptSkip, reason: "the calendar-system identifier does not change recurrence expansion; the bounded store keys duplicates by canonical immutable content"},
	"URL":            {event: true, disposition: propertyAcceptSkip, reason: "a linked resource does not change the occurrence set"},

	// Standard RFC 5545 properties that are grammatical only outside a
	// VEVENT. Encountered directly in a VEVENT they are unsupported foreign
	// semantics and use the generic property refusal.
	"PERCENT-COMPLETE": {disposition: propertyRefuse, refusal: "property", reason: "VTODO progress, not an event property"},
	"COMPLETED":        {disposition: propertyRefuse, refusal: "property", reason: "VTODO completion time, not an event property"},
	"DUE":              {disposition: propertyRefuse, refusal: "property", reason: "VTODO due time, not an event property"},
	"FREEBUSY":         {disposition: propertyRefuse, refusal: "property", reason: "VFREEBUSY period data, not an event property"},
	"TZID":             {disposition: propertyRefuse, refusal: "property", reason: "VTIMEZONE identifier property, not an event property (TZID is also a date-time parameter)"},
	"TZNAME":           {disposition: propertyRefuse, refusal: "property", reason: "VTIMEZONE display name, not an event property"},
	"TZOFFSETFROM":     {disposition: propertyRefuse, refusal: "property", reason: "VTIMEZONE transition data, not an event property"},
	"TZOFFSETTO":       {disposition: propertyRefuse, refusal: "property", reason: "VTIMEZONE transition data, not an event property"},
	"TZURL":            {disposition: propertyRefuse, refusal: "property", reason: "VTIMEZONE source metadata, not an event property"},
	"ACTION":           {disposition: propertyRefuse, refusal: "property", reason: "VALARM action, not an event property"},
	"REPEAT":           {disposition: propertyRefuse, refusal: "property", reason: "VALARM repetition count, not an event property"},
	"TRIGGER":          {disposition: propertyRefuse, refusal: "property", reason: "VALARM trigger, not an event property"},
}

// extensionPropertyClassifications covers the non-RFC-5545 names the
// decoder deliberately recognizes. EXRULE is the RFC 2445 predecessor shape
// exporters still emit; the X-VIRELAI properties are the store's own arm
// state, not foreign calendar metadata.
var extensionPropertyClassifications = map[string]propertySpec{
	"EXRULE":         {event: true, disposition: propertyRefuse, refusal: "exrule", reason: "the legacy exclusion rule changes the recurrence set"},
	"X-VIRELAI-OFF":  {event: true, disposition: propertyAcceptPreserve, refusal: "x-virelai", reason: "the store's arm switch"},
	"X-VIRELAI-NEXT": {event: true, disposition: propertyAcceptPreserve, refusal: "x-virelai", reason: "the store's persisted next-fire cursor"},
	"X-VIRELAI-HHMM": {event: true, disposition: propertyAcceptPreserve, refusal: "x-virelai", reason: "the store's editable civil clock field"},
}

func classifyProperty(name string) (propertySpec, bool) {
	if spec, ok := rfc5545Properties[name]; ok {
		return spec, true
	}
	spec, ok := extensionPropertyClassifications[name]
	return spec, ok
}
