package llm

import "testing"

func TestStripLeakedMarkup(t *testing.T) {
	fields := []string{"root_cause", "evidence"}
	cases := []struct {
		name, in, want string
		cut            bool
	}{
		{"clean text unchanged", "Tasks are OOM-killed at 512 MiB.", "Tasks are OOM-killed at 512 MiB.", false},
		{"closing field tag and parameter block", "Real cause.</root_cause>\n<parameter name=\"evidence\">[\"Stopped tasks: exit 137\"]", "Real cause.", true},
		{"parameter block without the closing tag", "Real cause. <parameter name=\"evidence\">[\"x\"]", "Real cause.", true},
		{"invoke block", "Real cause.\n<invoke name=\"StructuredOutput\">", "Real cause.", true},
		{"namespaced tag", "Real cause.\n</" + "antml:parameter>", "Real cause.", true},
		{"namespaced opening tag", "Real cause. <" + "antml:invoke name=\"x\">", "Real cause.", true},
		{"closing parameter tag", "Real cause.</parameter>", "Real cause.", true},
		{"function_calls block", "Real cause.<function_calls>", "Real cause.", true},
		{"first tag wins", "A.</evidence> B.</root_cause>", "A.", true},
		{"markup only", "</root_cause>", "", true},
		{"case-insensitive", "A.</ROOT_CAUSE>", "A.", true},
		{"prose with angle brackets kept", "the <parameter store> value and <none>", "the <parameter store> value and <none>", false},
		{"unrelated closing tag kept", "the health page returned </html> after a 502", "the health page returned </html> after a 502", false},
	}
	for _, c := range cases {
		got, cut := StripLeakedMarkup(c.in, fields...)
		if got != c.want || cut != c.cut {
			t.Errorf("%s: got %q %v, want %q %v", c.name, got, cut, c.want, c.cut)
		}
	}
	// Without field names only tool-call tags count: a field's closing tag alone is kept.
	if got, cut := StripLeakedMarkup("A.</root_cause>"); cut || got != "A.</root_cause>" {
		t.Errorf("no fields: got %q %v", got, cut)
	}
}
