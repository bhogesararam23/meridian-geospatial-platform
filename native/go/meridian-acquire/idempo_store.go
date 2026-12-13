package main

import (
	"encoding/json"
	"os"
	"sync"
)

// fileIdempo is an optional durable idempotency cache for worker restarts.
// Not a distributed lease manager — single-process file under archive root.
type fileIdempo struct {
	path string
	mu   sync.Mutex
	m    map[string]Result
}

func openIdempoFile(path string) *fileIdempo {
	f := &fileIdempo{path: path, m: map[string]Result{}}
	data, err := os.ReadFile(path)
	if err != nil {
		return f
	}
	_ = json.Unmarshal(data, &f.m)
	if f.m == nil {
		f.m = map[string]Result{}
	}
	return f
}

func (f *fileIdempo) get(key string) (Result, bool) {
	f.mu.Lock()
	defer f.mu.Unlock()
	r, ok := f.m[key]
	return r, ok
}

func (f *fileIdempo) put(key string, r Result) {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.m[key] = r
	// Best-effort durable write (no fsync storm); OK for research leases.
	b, err := json.Marshal(f.m)
	if err != nil {
		return
	}
	_ = os.WriteFile(f.path, b, 0o644)
}
