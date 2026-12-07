package main

import "testing"

func TestAppNameFromDir(t *testing.T) {
	for in, want := range map[string]string{
		"bos-v1.5": "bos-v1-5", "My_App": "my-app", "irona": "irona", "static-site": "static-site",
		"..odd..name..": "odd-name", "a  b": "a-b",
	} {
		if got := appNameFromDir(in); got != want {
			t.Errorf("appNameFromDir(%q) = %q, want %q", in, got, want)
		}
	}
}
