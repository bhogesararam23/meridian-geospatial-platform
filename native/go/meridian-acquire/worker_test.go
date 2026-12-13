package main

import (
	"bytes"
	"encoding/json"
	"fmt"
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
	code := runWorker(4, &in, &out, "", 0, "")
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
		var raw map[string]any
		if err := json.Unmarshal([]byte(line), &raw); err != nil {
			t.Fatal(err)
		}
		if raw["mode"] == "metrics" {
			continue
		}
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

func TestWorkerIdempotencyKey(t *testing.T) {
	dir := t.TempDir()
	root := filepath.Join(dir, "archive")
	_ = os.MkdirAll(filepath.Join(root, "blobs"), 0o755)

	var in bytes.Buffer
	line, _ := json.Marshal(map[string]any{
		"ticket_version":  1,
		"op":              "has_blob",
		"archive_root":    root,
		"expected_sha":    strings.Repeat("b", 64),
		"idempotency_key": "k1",
	})
	in.Write(line)
	in.WriteByte('\n')
	in.Write(line)
	in.WriteByte('\n')
	in.WriteString("quit\n")

	var out bytes.Buffer
	// concurrency=1 so the second ticket sees the cached first result
	if code := runWorker(1, &in, &out, "", 0, ""); code != 0 {
		t.Fatalf("exit %d", code)
	}
	lines := strings.Split(strings.TrimSpace(out.String()), "\n")
	replays := 0
	results := 0
	for _, line := range lines[1:] {
		var raw map[string]any
		if err := json.Unmarshal([]byte(line), &raw); err != nil {
			t.Fatal(err)
		}
		if raw["mode"] == "metrics" {
			continue
		}
		results++
		if raw["idempotent_replay"] == true {
			replays++
		}
	}
	if results < 2 {
		t.Fatalf("expected 2 results, got %d out=%s", results, out.String())
	}
	if replays != 1 {
		t.Fatalf("expected 1 replay, got %d out=%s", replays, out.String())
	}
}

func TestWorkerMetricsControl(t *testing.T) {
	dir := t.TempDir()
	root := filepath.Join(dir, "archive")
	_ = os.MkdirAll(filepath.Join(root, "blobs"), 0o755)

	var in bytes.Buffer
	// Missing blob → completed_err path
	line, _ := json.Marshal(map[string]any{
		"ticket_version": 1,
		"op":             "has_blob",
		"archive_root":   root,
		"expected_sha":   strings.Repeat("a", 64),
	})
	in.Write(line)
	in.WriteByte('\n')
	in.WriteString("metrics\n")
	in.WriteString("quit\n")

	var out bytes.Buffer
	code := runWorker(2, &in, &out, "", 0, "")
	if code != 0 {
		t.Fatalf("exit %d out=%s", code, out.String())
	}
	lines := strings.Split(strings.TrimSpace(out.String()), "\n")
	var sawMetrics bool
	var accepted float64
	for _, line := range lines {
		var raw map[string]any
		if err := json.Unmarshal([]byte(line), &raw); err != nil {
			t.Fatal(err)
		}
		if raw["mode"] == "metrics" {
			sawMetrics = true
			accepted, _ = raw["accepted"].(float64)
			if raw["version"] != AcquireVersion {
				t.Fatalf("version %v", raw["version"])
			}
		}
	}
	if !sawMetrics {
		t.Fatalf("no metrics line: %s", out.String())
	}
	if accepted < 1 {
		t.Fatalf("accepted=%v out=%s", accepted, out.String())
	}
}

func TestWorkerDrainEmitsDrainingMetrics(t *testing.T) {
	var in bytes.Buffer
	in.WriteString("drain\n")
	ticket, _ := json.Marshal(map[string]any{
		"ticket_version": 1,
		"op":             "has_blob",
		"archive_root":   t.TempDir(),
		"expected_sha":   strings.Repeat("d", 64),
		"dataset_id":     "after-drain",
	})
	in.Write(ticket)
	in.WriteByte('\n')
	in.WriteString("metrics\n")
	in.WriteString("quit\n")
	var out bytes.Buffer
	code := runWorker(1, &in, &out, "", 0, "")
	if code != 0 {
		t.Fatalf("exit %d out=%s", code, out.String())
	}
	lines := strings.Split(strings.TrimSpace(out.String()), "\n")
	var sawDrain bool
	var sawCancelled bool
	var rejected float64
	for _, line := range lines {
		var raw map[string]any
		if err := json.Unmarshal([]byte(line), &raw); err != nil {
			t.Fatal(err)
		}
		if raw["draining"] == true {
			sawDrain = true
			if raw["mode"] != "metrics" {
				t.Fatalf("drain line mode=%v", raw["mode"])
			}
		}
		if raw["error"] == "cancelled" {
			sawCancelled = true
		}
		if raw["mode"] == "metrics" {
			if v, ok := raw["rejected_while_draining"].(float64); ok {
				rejected = v
			}
		}
		if raw["ready"] == true {
			controls, _ := raw["controls"].([]any)
			joined := fmt.Sprint(controls)
			if !strings.Contains(joined, "drain") {
				t.Fatalf("controls missing drain: %v", controls)
			}
		}
	}
	if !sawDrain {
		t.Fatalf("no draining metrics: %s", out.String())
	}
	if !sawCancelled {
		t.Fatalf("expected cancelled ticket after drain: %s", out.String())
	}
	if rejected < 1 {
		t.Fatalf("rejected_while_draining=%v out=%s", rejected, out.String())
	}
}

func TestWorkerDurableIdempoFile(t *testing.T) {
	dir := t.TempDir()
	root := filepath.Join(dir, "archive")
	_ = os.MkdirAll(filepath.Join(root, "blobs"), 0o755)
	idempo := filepath.Join(dir, "idempo.json")

	line, _ := json.Marshal(map[string]any{
		"ticket_version":  1,
		"op":              "has_blob",
		"archive_root":    root,
		"expected_sha":    strings.Repeat("c", 64),
		"idempotency_key": "durable-1",
	})

	var in1 bytes.Buffer
	in1.Write(line)
	in1.WriteByte('\n')
	in1.WriteString("quit\n")
	var out1 bytes.Buffer
	if runWorker(1, &in1, &out1, idempo, 0, "") != 0 {
		t.Fatalf("first worker: %s", out1.String())
	}
	if _, err := os.Stat(idempo); err != nil {
		t.Fatalf("idempo file missing: %v", err)
	}

	// New worker process (new maps) but same file — should replay
	var in2 bytes.Buffer
	in2.Write(line)
	in2.WriteByte('\n')
	in2.WriteString("quit\n")
	var out2 bytes.Buffer
	if runWorker(1, &in2, &out2, idempo, 0, "") != 0 {
		t.Fatalf("second worker: %s", out2.String())
	}
	replay := false
	for _, line := range strings.Split(strings.TrimSpace(out2.String()), "\n")[1:] {
		var raw map[string]any
		_ = json.Unmarshal([]byte(line), &raw)
		if raw["mode"] == "metrics" {
			continue
		}
		if raw["idempotent_replay"] == true {
			replay = true
		}
	}
	if !replay {
		t.Fatalf("expected durable replay: %s", out2.String())
	}
}

func TestWorkerRateTableBanner(t *testing.T) {
	dir := t.TempDir()
	root := filepath.Join(dir, "archive")
	_ = os.MkdirAll(filepath.Join(root, "blobs"), 0o755)
	tablePath := filepath.Join(dir, "rates.json")
	_ = os.WriteFile(tablePath, []byte(`{"default":2,"datasets":{"ds-a":1}}`), 0o644)

	line, _ := json.Marshal(map[string]any{
		"ticket_version": 1,
		"op":             "has_blob",
		"archive_root":   root,
		"expected_sha":   strings.Repeat("d", 64),
		"dataset_id":     "ds-a",
	})
	var in bytes.Buffer
	in.Write(line)
	in.WriteByte('\n')
	in.WriteString("quit\n")
	var out bytes.Buffer
	if runWorker(1, &in, &out, "", 0, tablePath) != 0 {
		t.Fatalf("worker: %s", out.String())
	}
	first := strings.Split(strings.TrimSpace(out.String()), "\n")[0]
	var ready map[string]any
	if err := json.Unmarshal([]byte(first), &ready); err != nil {
		t.Fatal(err)
	}
	if ready["rate_table"] != true {
		t.Fatalf("rate_table banner: %v", ready)
	}
	if ready["rate_datasets"].(float64) != 1 {
		t.Fatalf("rate_datasets=%v", ready["rate_datasets"])
	}
}

func TestWorkerRateLimitedMetric(t *testing.T) {
	dir := t.TempDir()
	root := filepath.Join(dir, "archive")
	_ = os.MkdirAll(filepath.Join(root, "blobs"), 0o755)
	tablePath := filepath.Join(dir, "rates.json")
	// Extremely low rate so a burst of tickets trips the limiter.
	_ = os.WriteFile(tablePath, []byte(`{"default":0.0001,"datasets":{}}`), 0o644)

	line, _ := json.Marshal(map[string]any{
		"ticket_version": 1,
		"op":             "has_blob",
		"archive_root":   root,
		"expected_sha":   strings.Repeat("e", 64),
		"dataset_id":     "burst",
	})
	var in bytes.Buffer
	for i := 0; i < 8; i++ {
		in.Write(line)
		in.WriteByte('\n')
	}
	in.WriteString("metrics\n")
	in.WriteString("quit\n")
	var out bytes.Buffer
	if runWorker(4, &in, &out, "", 0, tablePath) != 0 {
		t.Fatalf("worker: %s", out.String())
	}
	var rateLimited float64
	sawRL := false
	for _, line := range strings.Split(strings.TrimSpace(out.String()), "\n") {
		var raw map[string]any
		if err := json.Unmarshal([]byte(line), &raw); err != nil {
			continue
		}
		if raw["error"] == "rate_limited" {
			sawRL = true
		}
		if raw["mode"] == "metrics" {
			if v, ok := raw["rate_limited"].(float64); ok {
				rateLimited = v
			}
		}
	}
	if !sawRL {
		t.Fatalf("expected rate_limited results: %s", out.String())
	}
	if rateLimited < 1 {
		t.Fatalf("rate_limited metric=%v out=%s", rateLimited, out.String())
	}
}
