package main

import "testing"

func TestParseJobTicketOK(t *testing.T) {
	raw := []byte(`{
		"protocol": "meridian-job-v1",
		"job_id": "j1",
		"kind": "fetch",
		"status": "pending",
		"idempotency_key": "k1",
		"max_attempts": 3,
		"retry_budget_s": 60,
		"attempt": 0
	}`)
	jt, err := ParseJobTicket(raw)
	if err != nil {
		t.Fatal(err)
	}
	if jt.JobID != "j1" || jt.Kind != "fetch" {
		t.Fatalf("unexpected %+v", jt)
	}
	refuse, why := JobShouldRefuse(jt)
	if refuse {
		t.Fatalf("should accept pending: %s", why)
	}
}

func TestParseJobTicketRefuseCancel(t *testing.T) {
	raw := []byte(`{
		"protocol": "meridian-job-v1",
		"job_id": "j2",
		"kind": "hash",
		"status": "pending",
		"idempotency_key": "k2",
		"max_attempts": 2,
		"retry_budget_s": 10,
		"cancel_requested": true
	}`)
	jt, err := ParseJobTicket(raw)
	if err != nil {
		t.Fatal(err)
	}
	refuse, why := JobShouldRefuse(jt)
	if !refuse || why != "cancel_requested" {
		t.Fatalf("refuse=%v why=%s", refuse, why)
	}
}

func TestParseJobTicketBadProtocol(t *testing.T) {
	_, err := ParseJobTicket([]byte(`{"protocol":"nope","job_id":"x","kind":"k","status":"pending","idempotency_key":"i","max_attempts":1,"retry_budget_s":1}`))
	if err == nil {
		t.Fatal("expected error")
	}
}
