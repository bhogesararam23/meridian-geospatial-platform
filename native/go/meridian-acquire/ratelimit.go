package main

import (
	"sync"
	"time"
)

// tokenBucket is a simple per-key rate limiter for co-located workers.
// Not a distributed quota system — measure before replacing with Redis.
type tokenBucket struct {
	mu       sync.Mutex
	rate     float64 // tokens per second
	capacity float64
	tokens   map[string]float64
	last     map[string]time.Time
}

func newTokenBucket(ratePerSec float64, burst float64) *tokenBucket {
	if ratePerSec <= 0 {
		ratePerSec = 1
	}
	if burst < 1 {
		burst = 1
	}
	return &tokenBucket{
		rate:     ratePerSec,
		capacity: burst,
		tokens:   map[string]float64{},
		last:     map[string]time.Time{},
	}
}

// allow returns true if a token was consumed for key.
func (b *tokenBucket) allow(key string) bool {
	if key == "" {
		key = "_"
	}
	now := time.Now()
	b.mu.Lock()
	defer b.mu.Unlock()
	tok, ok := b.tokens[key]
	if !ok {
		tok = b.capacity
	}
	last, ok := b.last[key]
	if ok {
		elapsed := now.Sub(last).Seconds()
		tok += elapsed * b.rate
		if tok > b.capacity {
			tok = b.capacity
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
