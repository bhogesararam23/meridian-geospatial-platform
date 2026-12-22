package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
)

// workerMetrics is a lock-free counter snapshot for the acquire worker.
type workerMetrics struct {
	accepted      atomic.Uint64
	completedOK   atomic.Uint64
	completedErr  atomic.Uint64
	rejectedDrain atomic.Uint64
	rateLimited   atomic.Uint64
	inFlight      atomic.Int64
}

func (m *workerMetrics) snapshot(concurrency int) map[string]any {
	return map[string]any{
		"ok":                      true,
		"mode":                    "metrics",
		"version":                 AcquireVersion,
		"concurrency":             concurrency,
		"accepted":                m.accepted.Load(),
		"completed_ok":            m.completedOK.Load(),
		"completed_err":           m.completedErr.Load(),
		"rejected_while_draining": m.rejectedDrain.Load(),
		"rate_limited":            m.rateLimited.Load(),
		"in_flight":               m.inFlight.Load(),
	}
}

// runWorker reads one JSON ticket per stdin line, executes with bounded
// concurrency, and writes one JSON result per line. Control lines:
//
//	quit / exit — stop after draining in-flight work
//	metrics / stats — emit a metrics snapshot (does not consume a slot)
func runWorker(concurrency int, r io.Reader, w io.Writer, idempoPath string, ratePerSec float64, rateTablePath string) int {
	if concurrency < 1 {
		concurrency = 1
	}
	if concurrency > 64 {
		concurrency = 64
	}
	sem := make(chan struct{}, concurrency)
	var wg sync.WaitGroup
	var mu sync.Mutex
	var stopping atomic.Bool
	var metrics workerMetrics
	idempo := make(map[string]Result)
	var idempoMu sync.Mutex
	var durable *fileIdempo
	if idempoPath != "" {
		durable = openIdempoFile(idempoPath)
	}
	var limiter *tokenBucket
	var table *rateTable
	if rateTablePath != "" {
		loaded, err := loadRateTable(rateTablePath)
		if err != nil {
			fmt.Fprintln(os.Stderr, "rate-table:", err)
			return 1
		}
		table = loaded
		burst := table.Default
		if burst < 1 {
			burst = 1
		}
		limiter = newTokenBucketFromTable(table, burst)
	} else if ratePerSec > 0 {
		burst := ratePerSec
		if burst < 1 {
			burst = 1
		}
		limiter = newTokenBucket(ratePerSec, burst)
	}
	enc := json.NewEncoder(w)
	scanner := bufio.NewScanner(r)
	// Large tickets (base64-ish metadata) — 16 MiB line cap.
	buf := make([]byte, 0, 64*1024)
	scanner.Buffer(buf, 16<<20)

	nDatasets := 0
	if table != nil {
		nDatasets = len(table.Datasets)
	}
	ready, _ := json.Marshal(map[string]any{
		"ok":            true,
		"service":       "meridian-acquire",
		"mode":          "worker",
		"version":       AcquireVersion,
		"concurrency":   concurrency,
		"ready":         true,
		"controls":      []string{"quit", "exit", "drain", "metrics", "stats"},
		"idempo_file":   idempoPath != "",
		"rate_per_sec":  ratePerSec,
		"rate_table":    rateTablePath != "",
		"rate_datasets": nDatasets,
	})
	fmt.Fprintln(w, string(ready))

	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}
		low := strings.ToLower(line)
		if low == "quit" || low == "exit" {
			stopping.Store(true)
			break
		}
		if low == "drain" {
			// Observable drain: stop accepting new tickets; reject with
			// cancelled until quit/exit. In-flight work still finishes.
			stopping.Store(true)
			mu.Lock()
			snap := metrics.snapshot(concurrency)
			snap["draining"] = true
			_ = enc.Encode(snap)
			mu.Unlock()
			continue
		}
		if low == "metrics" || low == "stats" {
			mu.Lock()
			snap := metrics.snapshot(concurrency)
			if stopping.Load() {
				snap["draining"] = true
			}
			_ = enc.Encode(snap)
			mu.Unlock()
			continue
		}
		if stopping.Load() {
			metrics.rejectedDrain.Add(1)
			var t Ticket
			_ = json.Unmarshal([]byte(line), &t)
			mu.Lock()
			_ = enc.Encode(Result{
				OK:        false,
				Error:     "cancelled",
				DatasetID: t.DatasetID,
			})
			mu.Unlock()
			continue
		}
		data := []byte(line)
		metrics.accepted.Add(1)
		sem <- struct{}{}
		metrics.inFlight.Add(1)
		wg.Add(1)
		go func(payload []byte) {
			defer wg.Done()
			defer func() {
				metrics.inFlight.Add(-1)
				<-sem
			}()
			var t Ticket
			_ = json.Unmarshal(payload, &t)
			if limiter != nil {
				key := t.DatasetID
				if key == "" {
					key = t.URL
				}
				if key == "" {
					key = t.SourcePath
				}
				if !limiter.allow(key) {
					metrics.completedErr.Add(1)
					metrics.rateLimited.Add(1)
					mu.Lock()
					_ = enc.Encode(Result{
						OK:        false,
						Error:     "rate_limited",
						DatasetID: t.DatasetID,
					})
					mu.Unlock()
					return
				}
			}
			if t.IdempotencyKey != "" {
				idempoMu.Lock()
				cached, hit := idempo[t.IdempotencyKey]
				idempoMu.Unlock()
				if !hit && durable != nil {
					cached, hit = durable.get(t.IdempotencyKey)
				}
				if hit {
					cached.IdempotentReplay = true
					metrics.completedOK.Add(1)
					mu.Lock()
					_ = enc.Encode(cached)
					mu.Unlock()
					return
				}
			}
			res := runTicketJSON(payload)
			if res.OK {
				metrics.completedOK.Add(1)
			} else {
				metrics.completedErr.Add(1)
			}
			if t.IdempotencyKey != "" {
				idempoMu.Lock()
				idempo[t.IdempotencyKey] = res
				idempoMu.Unlock()
				if durable != nil {
					durable.put(t.IdempotencyKey, res)
				}
			}
			mu.Lock()
			_ = enc.Encode(res)
			mu.Unlock()
		}(data)
	}
	wg.Wait()
	// Final metrics line so callers can observe drained state.
	mu.Lock()
	_ = enc.Encode(metrics.snapshot(concurrency))
	mu.Unlock()
	if err := scanner.Err(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	return 0
}

func parseConcurrency(args []string) int {
	n := 4
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--concurrency" || a == "-c" {
			if i+1 < len(args) {
				if v, err := strconv.Atoi(args[i+1]); err == nil {
					n = v
				}
			}
		} else if strings.HasPrefix(a, "--concurrency=") {
			if v, err := strconv.Atoi(strings.TrimPrefix(a, "--concurrency=")); err == nil {
				n = v
			}
		}
	}
	if env := os.Getenv("MERIDIAN_ACQUIRE_CONCURRENCY"); env != "" {
		if v, err := strconv.Atoi(env); err == nil {
			n = v
		}
	}
	return n
}

func parseIdempoFile(args []string) string {
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--idempo-file" {
			if i+1 < len(args) {
				return args[i+1]
			}
		} else if strings.HasPrefix(a, "--idempo-file=") {
			return strings.TrimPrefix(a, "--idempo-file=")
		}
	}
	if env := os.Getenv("MERIDIAN_ACQUIRE_IDEMPO_FILE"); env != "" {
		return env
	}
	return ""
}

func parseRatePerSec(args []string) float64 {
	for i := 0; i < len(args); i++ {
		a := args[i]
		raw := ""
		if a == "--rate-per-sec" && i+1 < len(args) {
			raw = args[i+1]
		} else if strings.HasPrefix(a, "--rate-per-sec=") {
			raw = strings.TrimPrefix(a, "--rate-per-sec=")
		}
		if raw != "" {
			if v, err := strconv.ParseFloat(raw, 64); err == nil {
				return v
			}
		}
	}
	if env := os.Getenv("MERIDIAN_ACQUIRE_RATE_PER_SEC"); env != "" {
		if v, err := strconv.ParseFloat(env, 64); err == nil {
			return v
		}
	}
	return 0
}

func parseRateTable(args []string) string {
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--rate-table" {
			if i+1 < len(args) {
				return args[i+1]
			}
		} else if strings.HasPrefix(a, "--rate-table=") {
			return strings.TrimPrefix(a, "--rate-table=")
		}
	}
	if env := os.Getenv("MERIDIAN_ACQUIRE_RATE_TABLE"); env != "" {
		return env
	}
	return ""
}
