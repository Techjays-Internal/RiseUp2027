package remediate

import (
	"strings"
	"testing"
)

// secretShapes are the secret shapes Redact promises to remove. In each, %s is replaced by the
// planted secret; min is the shortest secret the shape is defined for (token formats have a
// fixed minimum length).
var secretShapes = []struct {
	tmpl string
	min  int
}{
	{"DB_PASSWORD=%s", 8},
	{"db_password: %s", 8},
	{`"db_password": "%s"`, 8},
	{`"SecretString":"%s"`, 8},
	{"export API_KEY='%s'", 8},
	{"LITELLM_MASTER_KEY=%s", 8},
	{`master_key: "%s"`, 8},
	{`"signingKey": "%s"`, 8},
	{`{"name": "DB_PASSWORD", "value": "%s"}`, 8},
	{`{"value": "%s", "name": "STRIPE_TOKEN"}`, 8},
	{"postgres://app:%s@db.internal:5432/app", 8},
	{"Authorization: Bearer %s", 8},
	{"AKIA%s", 16},
	{"sk-ant-api03-%s", 20},
	{"ghp_%s", 36},
	{"glpat-%s", 20},
	{"eyJhbGciOiJIUzI1NiJ9.eyJ%s.c2lnbmF0dXJlLXNpZ25hdHVyZQ", 10},
	{"-----BEGIN RSA PRIVATE KEY-----\nMIIE%s\n-----END RSA PRIVATE KEY-----", 8},
	{"user ops+%s@example.com signed in", 8},
}

// plant turns raw fuzz bytes into a secret of the shape's alphabet and length (letters and
// digits; upper case and exactly 16 characters for AWS access key ids).
func plant(raw string, i int) string {
	const alnum = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
	var b strings.Builder
	for _, c := range []byte(raw) {
		b.WriteByte(alnum[int(c)%len(alnum)])
	}
	s := b.String()
	for len(s) < secretShapes[i].min {
		s += "x7Q"
	}
	if strings.HasPrefix(secretShapes[i].tmpl, "AKIA") {
		s = strings.ToUpper(s[:16])
	}
	return s
}

// logText keeps the surrounding log text to ordinary words on lines of its own.
func logText(s string) string {
	return strings.Map(func(r rune) rune {
		if r >= 'a' && r <= 'z' || r >= 'A' && r <= 'Z' || r >= '0' && r <= '9' || r == ' ' || r == '\n' {
			return r
		}
		return ' '
	}, s)
}

// FuzzRedact: a secret planted in any of the known secret shapes, among arbitrary log lines,
// never survives Redact.
func FuzzRedact(f *testing.F) {
	for i := range secretShapes {
		f.Add(uint8(i), "s3cr3tValue99", "level info starting", "listening on 8080")
	}
	f.Add(uint8(0), "", "", "")
	f.Add(uint8(11), "REDACTED", "x", "y")
	f.Fuzz(func(t *testing.T, idx uint8, raw, before, after string) {
		i := int(idx) % len(secretShapes)
		secret := plant(raw, i)
		line := strings.Replace(secretShapes[i].tmpl, "%s", secret, 1)
		in := logText(before) + "\n" + line + "\n" + logText(after)
		// The secret must not occur in the input other than where it was planted, nor in the
		// redaction markers (a secret "REDACTED" would match the marker itself).
		if strings.Count(in, secret) != 1 || strings.Contains("[REDACTED-PRIVATE-KEY][REDACTED-AWS-KEY][REDACTED-TOKEN][REDACTED-JWT]<redacted-email>", secret) {
			t.Skip()
		}
		if out := Redact(in); strings.Contains(out, secret) {
			t.Fatalf("secret %q survived redaction of %q:\n%s", secret, line, out)
		}
	})
}
