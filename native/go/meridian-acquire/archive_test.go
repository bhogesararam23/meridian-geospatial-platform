package main

import (
	"net/http"
	"testing"
	"time"
)

func TestRejectNonPublicHost(t *testing.T) {
	cases := []struct {
		url string
		ok  bool
	}{
		{"https://127.0.0.1/x", false},
		{"https://10.0.0.1/x", false},
		{"https://192.168.1.1/x", false},
		{"https://169.254.1.1/x", false},
		{"https://100.64.0.1/x", false},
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

func TestResolvePublicIPLiteral(t *testing.T) {
	_, ip, err := resolvePublicIP("https://93.184.216.34/x")
	if err != nil {
		t.Fatal(err)
	}
	if ip.String() != "93.184.216.34" {
		t.Fatalf("got %v", ip)
	}
}

func TestDefaultHTTPSMaxBytes(t *testing.T) {
	if defaultHTTPSMaxBytes != 512*1024*1024 {
		t.Fatalf("unexpected default %d", defaultHTTPSMaxBytes)
	}
}

func TestPinnedClientRejectsPrivateRedirect(t *testing.T) {
	client := pinnedHTTPSClient(5 * time.Second)
	// Exercise CheckRedirect directly with a crafted via chain.
	req, err := http.NewRequest(http.MethodGet, "https://127.0.0.1/private", nil)
	if err != nil {
		t.Fatal(err)
	}
	via := []*http.Request{req}
	err = client.CheckRedirect(req, via)
	if err == nil {
		t.Fatal("expected private redirect rejection")
	}
}
