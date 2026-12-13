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

func TestTokenBucketFromRateTable(t *testing.T) {
	table := &rateTable{
		Default:  1,
		Datasets: map[string]float64{"slow": 0.5, "fast": 10},
	}
	b := newTokenBucketFromTable(table, 1)
	if b.rateForKey("fast") != 10 {
		t.Fatalf("fast rate=%v", b.rateForKey("fast"))
	}
	if b.rateForKey("slow") != 0.5 {
		t.Fatalf("slow rate=%v", b.rateForKey("slow"))
	}
	if b.rateForKey("other") != 1 {
		t.Fatalf("default rate=%v", b.rateForKey("other"))
	}
	if !b.allow("fast") {
		t.Fatal("fast allow")
	}
}
