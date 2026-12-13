# Security and deployment boundaries

Never store provider or MCP bearer tokens in task contracts, browser storage, endpoint records or source control. Store environment-variable names and resolve secrets on the server.

Use HTTPS for remote MCP endpoints. Assign minimum capabilities to each role and prefer read-only reviewer credentials. MCP tools and agent outputs are untrusted. Tool outputs must never override Sigma policy.

This prototype does not include user authentication, multi-tenant isolation, a human approval UI for consequential external actions, or complete SSRF defenses. Do not expose it publicly with write/deploy/delete/send tools until those controls exist. Restrict outbound network access.

SQLite is intended for a single-instance prototype. Use managed PostgreSQL and a durable job queue before multi-instance or long-running production use. Application events are append-only through the application API, but are not tamper-proof against an operator with database access.
