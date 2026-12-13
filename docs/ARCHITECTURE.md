# Sigma deployment and stateless execution architecture

## Design rule

Sigma is a mediation protocol and durable coordination service, not a long-lived agent process. API servers and Builder/Reviewer workers should be disposable. The job contract, event history, artifacts, approvals, provider references, and delivery state belong in durable storage.

## Target topology

```text
Human / Slack / Zapier / other clients
                 |
          HTTPS API + webhooks
                 |
       Authentication / policy
                 |
       Job and event database
       (PostgreSQL, durable)
                 |
       Transactional outbox / queue
                 |
          Stateless workers
          /             \
      Builder         Reviewer
          \             /
        Artifacts + review events
                 |
       Contract-based closure
                 |
       Webhook / Slack / Zapier
```

## Required semantics

- **Job identity:** clients submit an idempotency key; retries return the same job instead of creating duplicates.
- **Leased work:** a worker claims a queued job with a lease expiry and heartbeat. A crashed worker's lease expires and another worker can resume from the last committed event.
- **Bounded execution:** round, handoff, deadline, and tool-call budgets are persisted with the contract and checked by every worker.
- **Append-only history:** each state transition, artifact, review, tool invocation, approval, and delivery attempt is an event.
- **Transactional outbox:** job state and outgoing notifications are committed together; delivery is retried independently and deduplicated by event ID.
- **Human approval:** side-effecting MCP calls remain blocked until a human approval record is committed.
- **Replaceable integrations:** Slack, Zapier, and future clients use documented HTTP APIs and signed webhooks. None owns the canonical job state.
- **Secrets:** model and MCP credentials remain server-side; job contracts store credential references, never values.

## Rollout

1. Keep the current single-process SQLite preview for local/demo use.
2. Add a PostgreSQL store and migrations, then move tasks, events, endpoint configuration, approvals, idempotency records, and outbox rows into it.
3. Add a separate worker entry point that claims leased jobs; make task submission return a job ID immediately and expose status/events endpoints.
4. Add signed webhook subscriptions and an outbox dispatcher. Slack/Zapier become optional adapters over the same API.
5. Deploy API, workers, and dispatcher independently. Scale horizontally only after PostgreSQL is configured and all shared state is externalized.

## Current boundary

The present preview still runs mediation synchronously inside the API request and stores state in SQLite. This document describes the target architecture; it does not claim that multi-instance execution or Slack/Zapier delivery is already implemented. The Render preview must remain single-instance until the migration is complete.
