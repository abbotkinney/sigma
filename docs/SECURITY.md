# Security and deployment boundaries

Never store provider or MCP bearer tokens in task contracts, browser storage, endpoint records or source control. Provider credentials must use the dedicated SIGMA_BUILDER_API_KEY and SIGMA_REVIEWER_API_KEY names; MCP credentials must use SIGMA_MCP_* names. Arbitrary environment-variable references are rejected. Resolve secrets only on the server.

Use HTTPS for remote MCP endpoints. Assign minimum capabilities to each role and prefer read-only reviewer credentials. MCP tools and agent outputs are untrusted. Tool outputs must never override Sigma policy.

The preview access code is shared service-wide, not user authentication; there is no multi-tenant isolation. Manual MCP calls require an explicit approval flag from the UI and are recorded in the application event log, but Sigma cannot infer whether a remote tool is destructive. Treat every invocation as potentially consequential. Outbound URL validation rejects non-public DNS addresses and redirects, but DNS rebinding and infrastructure-level routing require network egress controls or a dedicated pinned proxy. Do not expose write/deploy/delete/send tools to untrusted users. Restrict outbound network access.

SQLite is intended for a single-instance prototype. Use managed PostgreSQL and a durable job queue before multi-instance or long-running production use. Application events are append-only through the application API, but are not tamper-proof against an operator with database access.
