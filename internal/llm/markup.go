package llm

import (
	"regexp"
	"strings"
	"unicode"
)

// Leaked tool-call markup. A provider that returns structured output through a tool call (the
// Claude Code CLI does) sometimes leaks the call's own markup into a string field: the field's
// text ends, its closing tag follows, and the remaining fields are glued on as raw markup, e.g.
//
//	"root_cause": "...real text.</root_cause>\n<parameter name=\"evidence\">[\"Stopped tasks: ...
//
// The JSON is still valid, so schema validation passes, but the field now carries text the model
// meant for other fields (a keyword scorer can match on it) and an approver sees raw markup.
// StripLeakedMarkup finds the first such tag and cuts the string there.

// toolMarkup matches the markup of a tool call: <parameter name=...>, <invoke name=...>, their
// closing tags, <function_calls> and any antml-namespaced tag, open or closed (a tag name followed
// by name=, by > or by the end of the text; "<parameter store>" is prose, not markup).
var toolMarkup = regexp.MustCompile(`(?i)<\s*/?\s*(?:antml:[a-z_]+|parameter|invoke|function_calls|function_results)(?:\s+name\s*=|\s*>|\s*$)`)

// StripLeakedMarkup cuts s at the first leaked tool-call tag: one of the tool-call tags above,
// or the closing tag of one of fields (</root_cause> for the field root_cause). It returns the
// text before the tag (trailing space trimmed) and whether anything was cut. Text without such
// a tag is returned unchanged, so it is safe to apply to every answer; ordinary angle brackets
// (<none>, a quoted </html>) are left alone unless they close one of fields.
func StripLeakedMarkup(s string, fields ...string) (string, bool) {
	cut := -1
	if loc := toolMarkup.FindStringIndex(s); loc != nil {
		cut = loc[0]
	}
	if len(fields) > 0 {
		lower := strings.ToLower(s)
		for _, f := range fields {
			if f == "" {
				continue
			}
			if i := strings.Index(lower, "</"+strings.ToLower(f)+">"); i >= 0 && (cut < 0 || i < cut) {
				cut = i
			}
		}
	}
	if cut < 0 {
		return s, false
	}
	return strings.TrimRightFunc(s[:cut], unicode.IsSpace), true
}
