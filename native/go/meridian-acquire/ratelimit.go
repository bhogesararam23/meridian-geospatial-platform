package main

import (
	"encoding/json"
	"os"
	"sync"
	"time"
)

// rateTable maps dataset keys to tokens/sec. Empty key / missing → Default.
type rateTable struct {
	Default  float64            `json:"default"`
	Datasets map[string]float64 `json:"datasets"`
}

func loadRateTable(path string) (*rateTable, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var t rateTable
	if err := json.Unmarshal(data, &t); err != nil {
		return nil, err
	}
	if t.Datasets == nil {
		t.Datasets = map[string]float64{}
	}
	return &t, nil
}

func (t *rateTable) rateFor(key string) float64 {
	if t == nil {
		return 0
	}
	if key != "" {
		if r, ok := t.Datasets[key]; ok && r > 0 {
			return r
		}
	}
	if t.Default > 0 {
		return t.Default
	}
	return 0
}

// tokenBucket is a per-key rate limiter for co-located workers.
// Supports a uniform rate or a policy-driven rate table.
// Not a distributed quota system — measure before replacing with Redis.
type tokenBucket struct {
	mu         sync.Mutex
	rate       float64 // default tokens per second (when table unset)
	capacity   float64
	table      *rateTable
	tokens     map[string]float64
	last       map[string]time.Time
	ratesCache map[string]float64
}

func newTokenBucket(ratePerSec float64, burst float64) *tokenBucket {
	if ratePerSec <= 0 {
		ratePerSec = 1
	}
	if burst < 1 {
		burst = 1
	}
	return &tokenBucket{
		rate:       ratePerSec,
		capacity:   burst,
		tokens:     map[string]float64{},
		last:       map[string]time.Time{},
		ratesCache: map[string]float64{},
	}
}

func newTokenBucketFromTable(table *rateTable, burst float64) *tokenBucket {
	def := 1.0
	if table != nil && table.Default > 0 {
		def = table.Default
	}
	b := newTokenBucket(def, burst)
	b.table = table
	return b
}

func (b *tokenBucket) rateForKey(key string) float64 {
	if r, ok := b.ratesCache[key]; ok {
		return r
	}
	r := b.rate
	if b.table != nil {
		if tr := b.table.rateFor(key); tr > 0 {
			r = tr
		}
	}
	b.ratesCache[key] = r
	return r
}

// allow returns true if a token was consumed for key.
func (b *tokenBucket) allow(key string) bool {
	if key == "" {
		key = "_"
	}
	now := time.Now()
	b.mu.Lock()
	defer b.mu.Unlock()
	rate := b.rateForKey(key)
	cap := b.capacity
	if rate > cap {
		cap = rate
	}
	tok, ok := b.tokens[key]
	if !ok {
		tok = cap
	}
	last, ok := b.last[key]
	if ok {
		elapsed := now.Sub(last).Seconds()
		tok += elapsed * rate
		if tok > cap {
			tok = cap
		}
	}
	b.last[key] = now
	if tok < 1 {
		b.tokens[key] = tok
		return false
	}
	b.tokens[key] = tok - 1
	return true
}
