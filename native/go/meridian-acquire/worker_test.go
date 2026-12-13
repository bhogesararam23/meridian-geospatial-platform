package main

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestWorkerHasBlobConcurrent(t *testing.T) {
	dir := t.TempDir()
	// Plant a known blob via publish ticket first (single-shot).
	payload := []byte("worker-cas-payload")
	src := filepath.Join(dir, "src.bin")
	if err := os.WriteFile(src, payload, 0o644); err != nil {
		t.Fatal(err)
	}
	root := filepath.Join(dir, "archive")
	pub, _ := json.Marshal(map[string]any{
		"ticket_version": 1,
		"op":             "publish",
		"archive_root":   root,
		"source_path":    src,
	})
	res := runTicketJSON(pub)
	if !res.OK {
		t.Fatalf("publish: %+v", res)
	}
	sha := res.SHA256
	if sha == "" {
		t.Fatal("missing sha")
	}

	var in bytes.Buffer
	for i := 0; i < 8; i++ {
		line, _ := json.Marshal(map[string]any{
			"ticket_version": 1,
			"op":             "has_blob",
			"archive_root":   root,
			"expected_sha":   sha,
		})
		in.Write(line)
		in.WriteByte('\n')
	}
	in.WriteString("quit\n")

	var out bytes.Buffer
	code := runWorker(4, &in, &out)
	if code != 0 {
		t.Fatalf("worker exit %d out=%s", code, out.String())
	}
	lines := strings.Split(strings.TrimSpace(out.String()), "\n")
	if len(lines) < 9 { // ready + 8 results
		t.Fatalf("expected >=9 lines, got %d: %s", len(lines), out.String())
	}
	var ready map[string]any
	if err := json.Unmarshal([]byte(lines[0]), &ready); err != nil {
		t.Fatal(err)
	}
	if ready["mode"] != "worker" || ready["ready"] != true {
		t.Fatalf("ready line: %v", ready)
	}
	okCount := 0
	for _, line := range lines[1:] {
		var r Result
		if err := json.Unmarshal([]byte(line), &r); err != nil {
			t.Fatal(err)
		}
		if r.OK && r.Exists != nil && *r.Exists {
			okCount++
		}
	}
	if okCount != 8 {
		t.Fatalf("has_blob ok count=%d out=%s", okCount, out.String())
	}
}
