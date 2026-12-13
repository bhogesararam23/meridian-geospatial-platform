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

// runWorker reads one JSON ticket per stdin line, executes with bounded
// concurrency, and writes one JSON result per line. Lines "quit" / "exit"
// or EOF stop after draining in-flight work.
func runWorker(concurrency int, r io.Reader, w io.Writer) int {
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
	enc := json.NewEncoder(w)
	scanner := bufio.NewScanner(r)
	// Large tickets (base64-ish metadata) — 16 MiB line cap.
	buf := make([]byte, 0, 64*1024)
	scanner.Buffer(buf, 16<<20)

	ready, _ := json.Marshal(map[string]any{
		"ok":          true,
		"service":     "meridian-acquire",
		"mode":        "worker",
		"version":     AcquireVersion,
		"concurrency": concurrency,
		"ready":       true,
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
		if stopping.Load() {
			break
		}
		data := []byte(line)
		sem <- struct{}{}
		wg.Add(1)
		go func(payload []byte) {
			defer wg.Done()
			defer func() { <-sem }()
			res := runTicketJSON(payload)
			mu.Lock()
			_ = enc.Encode(res)
			mu.Unlock()
		}(data)
	}
	wg.Wait()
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
