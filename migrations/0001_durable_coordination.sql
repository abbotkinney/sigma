-- Sigma PostgreSQL durable coordination schema.
-- Apply with a migration runner before enabling API/worker processes.
-- JSON payloads remain opaque to the database; state transitions are append-only events.

CREATE TABLE IF NOT EXISTS sigma_tasks (
    id TEXT PRIMARY KEY,
    intent TEXT NOT NULL,
    contract JSONB NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('QUEUED','RUNNING','COMPLETED','BLOCKED','REJECTED')),
    result JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sigma_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES sigma_tasks(id),
    seq BIGINT NOT NULL,
    kind TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(task_id, seq)
);
CREATE INDEX IF NOT EXISTS sigma_events_task_order ON sigma_events(task_id, seq);

CREATE TABLE IF NOT EXISTS sigma_idempotency (
    client_key TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES sigma_tasks(id),
    request_digest TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sigma_job_leases (
    task_id TEXT PRIMARY KEY REFERENCES sigma_tasks(id) ON DELETE CASCADE,
    worker_id TEXT NOT NULL,
    lease_token UUID NOT NULL,
    lease_until TIMESTAMPTZ NOT NULL,
    heartbeat_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempt INTEGER NOT NULL DEFAULT 1 CHECK (attempt > 0)
);
CREATE INDEX IF NOT EXISTS sigma_job_lease_expiry ON sigma_job_leases(lease_until);

CREATE TABLE IF NOT EXISTS sigma_outbox (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    topic TEXT NOT NULL,
    aggregate_id TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    delivered_at TIMESTAMPTZ,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT
);
CREATE INDEX IF NOT EXISTS sigma_outbox_pending ON sigma_outbox(available_at, event_id)
    WHERE delivered_at IS NULL;

CREATE TABLE IF NOT EXISTS sigma_webhook_subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    target_url TEXT NOT NULL,
    secret_ref TEXT NOT NULL,
    topics TEXT[] NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sigma_webhook_deliveries (
    event_id BIGINT NOT NULL REFERENCES sigma_outbox(event_id),
    subscription_id UUID NOT NULL REFERENCES sigma_webhook_subscriptions(id),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    delivered_at TIMESTAMPTZ,
    last_status INTEGER,
    last_error TEXT,
    PRIMARY KEY(event_id, subscription_id)
);
