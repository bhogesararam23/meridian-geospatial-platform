package main

import "testing"

func TestRejectNonPublicHost(t *testing.T) {
	cases := []struct {
		url string
		ok  bool
	}{
		{"https://127.0.0.1/x", false},
		{"https://10.0.0.1/x", false},
		{"https://192.168.1.1/x", false},
		{"https://169.254.1.1/x", false},
		{"https://[::1]/x", false},
		{"https://example.com/x", true},
	}
	for _, c := range cases {
		err := rejectNonPublicHost(c.url)
		if c.ok && err != nil {
			t.Fatalf("%s: unexpected error %v", c.url, err)
		}
		if !c.ok && err == nil {
			t.Fatalf("%s: expected rejection", c.url)
		}
	}
}
