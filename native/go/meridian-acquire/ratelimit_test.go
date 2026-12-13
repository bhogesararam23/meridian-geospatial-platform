package main

import (
	"testing"
	"time"
)

func TestTokenBucketBurstThenDeny(t *testing.T) {
	b := newTokenBucket(1, 2)
	if !b.allow("ds") {
		t.Fatal("first")
	}
	if !b.allow("ds") {
		t.Fatal("second (burst)")
	}
	if b.allow("ds") {
		t.Fatal("third should deny")
	}
	time.Sleep(1100 * time.Millisecond)
	if !b.allow("ds") {
		t.Fatal("after refill")
	}
}

func TestTokenBucketIndependentKeys(t *testing.T) {
	b := newTokenBucket(0.1, 1)
	if !b.allow("a") {
		t.Fatal("a")
	}
	if !b.allow("b") {
		t.Fatal("b independent")
	}
}
