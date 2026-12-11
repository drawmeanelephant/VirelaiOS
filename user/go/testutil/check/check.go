// Package check is the shared three-line err-check scaffold: it keeps
// failure line numbers at the call site and the message identical to the
// if-block it replaces.
package check

import "testing"

// OK fails the test with err when err is non-nil.
func OK(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}
