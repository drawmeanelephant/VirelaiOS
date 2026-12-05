package ical

import "strings"

// parameters.go — the declarative RFC 5545 property-parameter grammar.
//
// The content-line lexer proves only the generic param/SAFE-CHAR byte shape.
// This registry is the next domain layer: for each named property the bounded
// parser can admit, interpret, intentionally skip, or refuse by name, it says
// which defined standard parameters that property's production admits, how
// many times each may occur, and whether x-param/iana-param other-param may
// repeat. Parameter enumerated semantics remain deliberately relaxed where
// RFC 5545 admits x-name/iana-token extensions; fixed tokens, quoting,
// cardinality, URI shape, and multi-value shape are grammar and are enforced.
//
// X-VIRELAI-* entries are store-owned interpreted extensions, not opaque
// x-prop bytes. Their bounded production intentionally admits only repeating
// other-param: a VALUE or ENCODING spelling would reinterpret store state, so
// the narrower contract refuses it rather than borrowing x-prop's unrestricted
// icalparameter production.

type parameterRule struct {
	maxOccurrences int
	validate       func(parameter) bool
}

type propertyParameterGrammar struct {
	standard    map[string]parameterRule
	repeatOther bool
}

func oneValue(p parameter) bool {
	return len(p.values) == 1
}

func oneParamValue(p parameter) bool {
	return oneValue(p)
}

func oneUnquotedToken(p parameter) bool {
	return oneValue(p) && !p.values[0].quoted && tokenASCII(p.values[0].text)
}

func oneUnquotedNonEmpty(p parameter) bool {
	return oneValue(p) && !p.values[0].quoted && p.values[0].text != ""
}

func oneQuotedURI(p parameter) bool {
	return oneValue(p) && p.values[0].quoted && validURI(p.values[0].text)
}

func quotedURIList(p parameter) bool {
	if len(p.values) == 0 {
		return false
	}
	for _, v := range p.values {
		if !v.quoted || !validURI(v.text) {
			return false
		}
	}
	return true
}

func oneFixedToken(values ...string) func(parameter) bool {
	return func(p parameter) bool {
		if !oneValue(p) || p.values[0].quoted {
			return false
		}
		for _, value := range values {
			if asciiEqualFold(p.values[0].text, value) {
				return true
			}
		}
		return false
	}
}

// validMediaType is the RFC 4288 type/subtype lexical shape referenced by
// fmttypeparam. The registry does not try to know the IANA media-type registry;
// extension and registered names share this token alphabet.
func validMediaType(s string) bool {
	typeName, subtype, ok := strings.Cut(s, "/")
	if !ok || strings.Contains(subtype, "/") {
		return false
	}
	validPart := func(part string) bool {
		if part == "" || len(part) > 127 {
			return false
		}
		for i := 0; i < len(part); i++ {
			c := part[i]
			if c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' || c >= '0' && c <= '9' ||
				c == '!' || c == '#' || c == '$' || c == '&' || c == '.' || c == '+' || c == '-' || c == '^' || c == '_' {
				continue
			}
			return false
		}
		return true
	}
	return validPart(typeName) && validPart(subtype)
}

func oneMediaType(p parameter) bool {
	return oneValue(p) && !p.values[0].quoted && validMediaType(p.values[0].text)
}

// standardParameterRules is the complete RFC 5545 §3.2 parameter-name census.
// maxOccurrences is per property in the property grammar; these validators are
// the shape of one occurrence. Token-valued extension unions (CUTYPE, FBTYPE,
// PARTSTAT, RELTYPE and ROLE) accept the token alphabet because x-name and
// iana-token are explicit alternatives in their productions.
var standardParameterRules = map[string]parameterRule{
	"ALTREP":         {1, oneQuotedURI},
	"CN":             {1, oneParamValue},
	"CUTYPE":         {1, oneUnquotedToken},
	"DELEGATED-FROM": {1, quotedURIList},
	"DELEGATED-TO":   {1, quotedURIList},
	"DIR":            {1, oneQuotedURI},
	"ENCODING":       {1, oneFixedToken("8BIT", "BASE64")},
	"FMTTYPE":        {1, oneMediaType},
	"FBTYPE":         {1, oneUnquotedToken},
	"LANGUAGE":       {1, oneUnquotedToken},
	"MEMBER":         {1, quotedURIList},
	"PARTSTAT":       {1, oneUnquotedToken},
	"RANGE":          {1, oneFixedToken("THISANDFUTURE")},
	"RELATED":        {1, oneFixedToken("START", "END")},
	"RELTYPE":        {1, oneUnquotedToken},
	"ROLE":           {1, oneUnquotedToken},
	"RSVP":           {1, oneFixedToken("TRUE", "FALSE")},
	"SENT-BY":        {1, oneQuotedURI},
	"TZID":           {1, oneUnquotedNonEmpty},
	"VALUE":          {1, oneUnquotedToken},
}

// definedStandardParameter names every parameter RFC 5545 itself defines.
// Parameter names are uppercased ASCII by the lexer. Names outside this set
// are iana-param/x-param other-param; names inside it are reserved even on a
// property whose grammar does not admit them.
func definedStandardParameter(name string) bool {
	_, ok := standardParameterRules[name]
	return ok
}

func parameterGrammar(names ...string) propertyParameterGrammar {
	standard := make(map[string]parameterRule, len(names))
	for _, name := range names {
		rule, ok := standardParameterRules[name]
		if !ok {
			panic("unknown standard parameter grammar: " + name)
		}
		standard[name] = rule
	}
	return propertyParameterGrammar{standard: standard, repeatOther: true}
}

// propertyParameterGrammars is the centralized admission registry. The RFC
// standard-property entries cover the same 46-property census as
// classification.go; the four extension entries cover the parser's recognized
// non-RFC properties. Every production here admits repeating other-param, so
// repeatOther is explicit data rather than an assumption in the checker.
var propertyParameterGrammars = map[string]propertyParameterGrammar{
	// Calendar object properties.
	"CALSCALE": parameterGrammar(),
	"METHOD":   parameterGrammar(),
	"PRODID":   parameterGrammar(),
	"VERSION":  parameterGrammar(),

	// VEVENT properties.
	"ATTACH":         parameterGrammar("FMTTYPE", "ENCODING", "VALUE"),
	"ATTENDEE":       parameterGrammar("CUTYPE", "MEMBER", "ROLE", "PARTSTAT", "RSVP", "DELEGATED-TO", "DELEGATED-FROM", "SENT-BY", "CN", "DIR", "LANGUAGE"),
	"CATEGORIES":     parameterGrammar("LANGUAGE"),
	"CLASS":          parameterGrammar(),
	"COMMENT":        parameterGrammar("ALTREP", "LANGUAGE"),
	"CONTACT":        parameterGrammar("ALTREP", "LANGUAGE"),
	"CREATED":        parameterGrammar(),
	"DESCRIPTION":    parameterGrammar("ALTREP", "LANGUAGE"),
	"DTSTAMP":        parameterGrammar(),
	"DTSTART":        parameterGrammar("VALUE", "TZID"),
	"DTEND":          parameterGrammar("VALUE", "TZID"),
	"DURATION":       parameterGrammar(),
	"EXDATE":         parameterGrammar("VALUE", "TZID"),
	"GEO":            parameterGrammar(),
	"LAST-MODIFIED":  parameterGrammar(),
	"LOCATION":       parameterGrammar("ALTREP", "LANGUAGE"),
	"ORGANIZER":      parameterGrammar("CN", "DIR", "SENT-BY", "LANGUAGE"),
	"PRIORITY":       parameterGrammar(),
	"RDATE":          parameterGrammar("VALUE", "TZID"),
	"RECURRENCE-ID":  parameterGrammar("VALUE", "TZID", "RANGE"),
	"RELATED-TO":     parameterGrammar("RELTYPE"),
	"REQUEST-STATUS": parameterGrammar("LANGUAGE"),
	"RESOURCES":      parameterGrammar("ALTREP", "LANGUAGE"),
	"RRULE":          parameterGrammar(),
	"SEQUENCE":       parameterGrammar(),
	"STATUS":         parameterGrammar(),
	"SUMMARY":        parameterGrammar("ALTREP", "LANGUAGE"),
	"TRANSP":         parameterGrammar(),
	"UID":            parameterGrammar(),
	"URL":            parameterGrammar(),

	// Standard properties grammatical outside VEVENT, including the VALARM
	// properties the decoder validates before skipping the alarm component.
	"PERCENT-COMPLETE": parameterGrammar(),
	"COMPLETED":        parameterGrammar(),
	"DUE":              parameterGrammar("VALUE", "TZID"),
	"FREEBUSY":         parameterGrammar("FBTYPE"),
	"TZID":             parameterGrammar(),
	"TZNAME":           parameterGrammar("LANGUAGE"),
	"TZOFFSETFROM":     parameterGrammar(),
	"TZOFFSETTO":       parameterGrammar(),
	"TZURL":            parameterGrammar(),
	"ACTION":           parameterGrammar(),
	"REPEAT":           parameterGrammar(),
	"TRIGGER":          parameterGrammar("VALUE", "RELATED"),

	// Recognized extension properties. EXRULE is the legacy recurrence-rule
	// shape; X-VIRELAI parameters are deliberately narrower than opaque x-prop.
	"EXRULE":         parameterGrammar(),
	"X-VIRELAI-OFF":  parameterGrammar(),
	"X-VIRELAI-NEXT": parameterGrammar(),
	"X-VIRELAI-HHMM": parameterGrammar(),
}

func propertyParameterGrammarKnown(name string) bool {
	_, ok := propertyParameterGrammars[name]
	return ok
}

// malformedStandardParameters reports whether any defined parameter occurrence
// is malformed in its own production, independent of whether the containing
// property admits it. Callers use this to keep intrinsically malformed input on
// the lexical refusal while admission/cardinality failures keep property names.
func malformedStandardParameters(params []parameter) bool {
	for _, p := range params {
		if rule, ok := standardParameterRules[p.name]; ok && rule.validate != nil && !rule.validate(p) {
			return true
		}
	}
	return false
}

// admitPropertyParameters is the single admission/cardinality enforcement
// point for all callers. A defined standard parameter absent from the
// property's production refuses even when its value is well-formed. Unknown
// x/iana parameter names are other-param and may repeat where the property
// grammar says so; repeating the same other-param is grammatical and is not a
// cardinality violation.
func admitPropertyParameters(name string, params []parameter) bool {
	grammar, ok := propertyParameterGrammars[name]
	if !ok {
		return false
	}
	seen := make(map[string]int, len(params))
	for _, p := range params {
		if rule, admitted := grammar.standard[p.name]; admitted {
			seen[p.name]++
			if seen[p.name] > rule.maxOccurrences || rule.validate != nil && !rule.validate(p) {
				return false
			}
			continue
		}
		if definedStandardParameter(p.name) || !grammar.repeatOther {
			return false
		}
	}
	return true
}
