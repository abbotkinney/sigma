# Sigma

Sigma is not an AI model. It is a model-independent mediation runtime: the mirror between human intent and independent intelligence systems.

The human defines the objective. Sigma preserves that intent as a task contract, routes work to independent Builder and Reviewer agents, enforces bounded handoffs, records artifacts and findings, and decides when the task closes.

## CHIRP language integration

Sigma is the single human-facing mediator; CHIRP interpretation and signal generation remain specialist capabilities owned by Ghost-SDR and RTT-Ping. The current implementation status, boundaries, and integration sequence are documented in [`docs/CHIRP-MEDIATION-INTEGRATION.md`](docs/CHIRP-MEDIATION-INTEGRATION.md). This is an architecture plan, not a claim that a CHIRP LLM is trained or connected today.

## Access and preview bootstrap

The browser UI reads `GET /api/health` before deciding whether to show the access-code gate. If `SIGMA_ACCESS_TOKEN` is configured, API requests require that token. If no access token and no server-side model/MCP credentials are configured, the app opens in clearly labeled demo mode so a fresh preview is not permanently locked behind an unset password. If model or MCP credentials exist without an access token, the API fails closed with HTTP 503 and the UI explains the missing server configuration. In credential-free open demo mode, the API permits task simulation and read-only status only; agent changes, MCP connections, and tool invocation remain blocked. Never expose a model or MCP credential in the browser.

## Run
```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn sigma.api:app --reload
```
Open http://127.0.0.1:8000. The deterministic demo adapter runs without API keys; it is not an AI provider. Local SQLite mode returns immediately with HTTP 202 and runs the task in a FastAPI background task, exposing live task events to the UI. It is a single-process preview mode, not a durable worker queue.

## Preloaded MCP connections
On first launch Sigma seeds a curated public MCP starter set:
- DeepWiki (Cognition): public GitHub repository research.
- Microsoft Learn (Microsoft): official Microsoft and Azure documentation and code samples.
- OpenAI Developer Docs (OpenAI): official API, MCP, Codex, and developer documentation.
- Cloudflare Docs (Cloudflare): Workers, networking, security, and edge documentation.
- Communicate Developer Docs (Communicate): public API guide and OpenAPI overview.
- Context7 (Upstash): optional programming-library documentation endpoint, disabled by default because anonymous access is not guaranteed.

The first five are public documentation/research candidates; endpoint operators can change availability, rate limits, or access requirements. Context7 stays disabled until credentials or anonymous access are deliberately configured. These are candidates, not assumed-live connections. The UI identifies the listed operator and purpose, then shows the server-reported name/version, tool names, and handshake status only after a successful MCP initialize + tools/list request. Public endpoints may be rate-limited, change, or become unavailable. Users can remove any entry with × and add it again or register a custom Streamable HTTP endpoint.

Custom credentials are referenced by server environment-variable name and are never stored in browser state. The UI keeps operator identity separate from the server's self-reported MCP identity.

## MCP tool execution

After a successful discovery handshake, each published tool appears with its input schema. A user can open the schema, enter JSON arguments, and explicitly approve an invocation. Sigma re-handshakes immediately before calling the named tool, verifies that the server still publishes it, and writes an append-only application audit event containing the operator, server identity, tool, arguments, result, and approval flag. Tool calls are never silently executed merely because an endpoint was discovered.

Outbound MCP requests require HTTPS and public DNS addresses. Non-public destinations and redirects are rejected. This is defense-in-depth, not a substitute for network-level egress controls or a full DNS-pinning proxy.

## Agent connection checks

Each Builder and Reviewer card has a **Test connection** action. It sends a minimal request through the configured adapter and reports whether the provider responds. The deterministic demo adapter is explicitly labeled as not AI; a successful real-provider check confirms connectivity only, not work quality. Real model calls require server-side `SIGMA_BUILDER_API_KEY` and `SIGMA_REVIEWER_API_KEY` values and matching model configuration.

## Replaceable agents
Each role can use the deterministic demo adapter or an OpenAI-compatible chat-completions provider. The app includes presets for OpenAI, OpenRouter, Groq, Together AI, DeepSeek, Fireworks AI, Cerebras, and a custom compatible endpoint. Builder and Reviewer can use different providers and model IDs. Enter the exact model identifier published by the selected provider.

Real reasoning requires a provider API key on the server. Configure separate environment variables: `SIGMA_BUILDER_API_KEY` and `SIGMA_REVIEWER_API_KEY`. The app reports only whether each key exists; it never sends or returns key values to the browser. The preview does not currently offer in-app secret storage: add the values in the Render service's Environment settings, then use **Test real connection** in each role card. Saving a model selection alone does not activate real inference until its key exists and the connection test succeeds.

These presets use the OpenAI-compatible chat-completions interface. Provider feature support varies; in particular, models may differ in function/tool calling, context limits, and request parameters. Sigma tests a basic model response, while actual MCP tool use still requires the model to return valid tool calls. MCP bearer credentials must use SIGMA_MCP_* variables; arbitrary environment variable names are rejected to prevent credential exfiltration. A future native Sigma runtime can replace either adapter without changing the mediation protocol.

## Security boundary
Only use public endpoints you trust. MCP servers receive the prompts and tool arguments routed to them. Tool descriptions and results are untrusted input. Autonomous agents can invoke only tools explicitly annotated read-only by their MCP server. All other tools require a direct, human-approved invocation in the UI. The preview uses one shared access code, not per-user authentication or tenant isolation. URL checks reject non-public DNS destinations and redirects, but DNS rebinding and infrastructure-level routing still require network egress controls or a pinned proxy. SQLite is single-instance preview storage, not durable multi-instance storage. The local preview queues work in a FastAPI background task; the PostgreSQL mode uses the durable worker queue. The stateless API/worker, PostgreSQL, outbox and Slack/Zapier integration target is documented in `docs/ARCHITECTURE.md` and `docs/WORKER_PROTOCOL.md`. The initial PostgreSQL schema is in `migrations/0001_durable_coordination.sql`; it is a migration foundation, not a claim that the current preview already runs multi-instance. See docs/SECURITY.md.

## PostgreSQL queue and independent workers

Set `SIGMA_DATABASE_URL` to a PostgreSQL connection string on both the API and every worker process. In this mode, `POST /api/tasks` writes a QUEUED task, its intake event, idempotency record (when an `Idempotency-Key` header is supplied), and a queue notification row in one transaction, then returns HTTP 202. Reusing the same key and request returns the original task; reusing it for different input returns HTTP 409.

Run the API and one or more independent workers as separate processes:

```bash
uvicorn sigma.api:app --host 0.0.0.0 --port 8000
python -m sigma.worker
```

Workers claim jobs with PostgreSQL `FOR UPDATE SKIP LOCKED`, renew expiring leases, and can reclaim work after a worker disappears. Every worker task/event write is fenced by its current lease token, so an expired worker cannot overwrite the replacement worker's state. The worker is safe to run in multiple instances; PostgreSQL is the shared source of truth. Configure the same database URL and model-provider environment variables on each process. Do not point production workers at the local SQLite file.

The PostgreSQL queue integration tests run against a temporary PostgreSQL service in GitHub Actions. This implementation does not provision a database or change the Render preview deployment.
