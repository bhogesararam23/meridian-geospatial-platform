"""Workflow error taxonomy.

RetryableError — transient (DB hiccup, network, model timeout): retried
with backoff until max_attempts, then the stage dead-letters.
PermanentError — deterministic failure (bad input, policy denial,
corrupt artifact): dead-letters immediately, no retry.
"""


class WorkflowError(Exception):
    pass


class RetryableError(WorkflowError):
    pass


class PermanentError(WorkflowError):
    pass
