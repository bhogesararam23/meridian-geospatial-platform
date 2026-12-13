package main

import (
	"encoding/json"
	"fmt"
	"strings"
)

// JobProtocolVersion matches Python meridian.acquire.job_protocol.
const JobProtocolVersion = "meridian-job-v1"

// JobTicket is the durable Python↔Go work envelope (file/HTTP JSON).
// Distinct from Ticket (CAS/fetch ops): this tracks lifecycle, retry
// budget, and cancel — authorization remains Python-side.
type JobTicket struct {
	Protocol        string                 `json:"protocol"`
	JobID           string                 `json:"job_id"`
	Kind            string                 `json:"kind"`
	Status          string                 `json:"status"`
	Payload         map[string]interface{} `json:"payload"`
	IdempotencyKey  string                 `json:"idempotency_key"`
	DatasetID       string                 `json:"dataset_id"`
	Priority        int                    `json:"priority"`
	Attempt         int                    `json:"attempt"`
	MaxAttempts     int                    `json:"max_attempts"`
	RetryBudgetS    float64                `json:"retry_budget_s"`
	CancelRequested bool                   `json:"cancel_requested"`
	LastError       string                 `json:"last_error"`
}

var jobTerminal = map[string]bool{
	"succeeded": true, "failed": true, "cancelled": true,
	"dead_letter": true, "skipped": true,
}
var jobActive = map[string]bool{
	"pending": true, "leased": true, "running": true, "retry_wait": true,
}

// ParseJobTicket validates a meridian-job-v1 envelope.
func ParseJobTicket(raw []byte) (JobTicket, error) {
	var t JobTicket
	if err := json.Unmarshal(raw, &t); err != nil {
		return t, err
	}
	if err := validateJobTicket(t); err != nil {
		return t, err
	}
	return t, nil
}

func validateJobTicket(t JobTicket) error {
	if t.Protocol != JobProtocolVersion {
		return fmt.Errorf("unsupported protocol %q", t.Protocol)
	}
	if strings.TrimSpace(t.JobID) == "" {
		return fmt.Errorf("missing job_id")
	}
	if strings.TrimSpace(t.Kind) == "" {
		return fmt.Errorf("missing kind")
	}
	if strings.TrimSpace(t.IdempotencyKey) == "" {
		return fmt.Errorf("missing idempotency_key")
	}
	if !jobTerminal[t.Status] && !jobActive[t.Status] {
		return fmt.Errorf("unknown status %q", t.Status)
	}
	if t.MaxAttempts < 1 {
		return fmt.Errorf("max_attempts must be >= 1")
	}
	if t.Attempt < 0 {
		return fmt.Errorf("attempt must be >= 0")
	}
	if t.RetryBudgetS <= 0 {
		return fmt.Errorf("retry_budget_s must be positive")
	}
	return nil
}

// JobShouldRefuse reports whether a worker must not start the ticket.
func JobShouldRefuse(t JobTicket) (bool, string) {
	if t.CancelRequested {
		return true, "cancel_requested"
	}
	if jobTerminal[t.Status] {
		return true, "terminal:" + t.Status
	}
	if t.Attempt >= t.MaxAttempts {
		return true, "max_attempts_exhausted"
	}
	return false, ""
}
