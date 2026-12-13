# Durable worker and integration protocol

This document is the implementation contract for Sigma's PostgreSQL job runtime.
The schema is in `migrations/0001_durable_coordination.sql`.

## Job submission

1. The API validates the original task contract and computes a canonical SHA-256 digest of the request body.
2. If the client supplies an `Idempotency-Key`, insert the key and task in one transaction. A repeated key with the same digest returns the original task. A repeated key with a different digest returns HTTP 409.
3. New tasks enter `QUEUED`; the API returns HTTP 202 with the task ID. It does not run Builder or Reviewer inside the request.
4. The transaction appends the `INTAKE` event and inserts any notification into `sigma_outbox` before commit.

## Worker claim and recovery

A worker claims one task inside a short transaction using `SELECT ... FOR UPDATE SKIP LOCKED`, selecting the oldest `QUEUED` task or a `RUNNING` task whose lease has expired. It creates a random lease token and expiry, then commits before calling any model or MCP server.

Every heartbeat and state-changing write must match both `task_id` and `lease_token`. The token is a fencing token: a worker whose lease expired cannot overwrite progress made by its replacement. Workers renew leases while executing, and stop immediately if renewal fails.

A worker restart reconstructs its state from the task contract and ordered event log. It must not rely on process memory for round number, handoff count, artifacts, review decisions, deadlines, or tool-call budget. External model calls are not exactly-once; events record attempt identity and outputs so recovery can distinguish completed work from uncertain calls.

## Event and outbox atomicity

Every externally visible transition is written as an event in the same database transaction as the task state change. Notifications are inserted into `sigma_outbox` in that transaction. A separate dispatcher claims pending outbox rows with `FOR UPDATE SKIP LOCKED`, sends them, and records delivery attempts.

Webhook requests carry:
- `X-Sigma-Event-Id`: stable outbox event ID;
- `X-Sigma-Timestamp`: Unix seconds;
- `X-Sigma-Signature`: `v1=` plus lowercase hex HMAC-SHA256 over `timestamp + "." + raw_body`.

Receivers reject stale timestamps and compare signatures in constant time. Delivery is at-least-once; receivers deduplicate by event ID. Slack and Zapier are adapters over these webhooks and the job API, not sources of truth.

## Security and operational constraints

- Secrets are referenced by server-side secret names; never persist secret values in task contracts, events, or webhook payloads.
- Webhook targets must pass the same HTTPS and public-address checks as outbound MCP endpoints. Redirects are disabled.
- Side-effecting MCP calls require a durable approval record before execution.
- Worker concurrency is bounded globally and per provider. Leases do not grant additional authority.
- Do not deploy multiple API/worker instances against SQLite. Multi-instance mode is enabled only with PostgreSQL and the migration applied.
- The existing SQLite synchronous preview remains a demo path until the PostgreSQL adapter, worker process, dispatcher, and integration tests are complete.
