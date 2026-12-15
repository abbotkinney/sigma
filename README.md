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

## Preloaded MCP connections (automatic)

On first launch Sigma installs a small verified public starter set and automatically connects the enabled services at startup:
- DeepWiki (Cognition): public GitHub repository research; no API key required.
- Microsoft Learn (Microsoft): official Microsoft documentation and code samples; no API key required.
- OpenAI Developer Docs (OpenAI): official developer documentation; public read-only service.

Context7 (Upstash) remains preloaded but disabled because anonymous access is not guaranteed. No user action is needed for the three enabled integrations. Sigma negotiates the MCP protocol, calls `tools/list`, and stores the server-reported identity and tool schemas automatically. The UI polls while startup checks are running and displays the actual connection state. An endpoint is never labelled Connected until the handshake succeeds; failed endpoints are marked Unavailable.

The built-in documentation tools are available to configured real-model agents as read-only tools. Sigma also accepts tools explicitly annotated read-only by custom MCP servers. Unannotated or potentially destructive tools are not exposed to autonomous agents; they remain subject to explicit human approval in the manual tool interface.

Custom credentials are referenced by server environment-variable name and are never stored in browser state. The UI keeps operator identity separate from the server's self-reported MCP identity.

## MCP tool execution

After a successful discovery handshake, each published tool appears with its input schema. A user can open the schema, enter JSON arguments, and explicitly approve an invocation. Sigma re-handshakes immediately before calling the named tool, verifies that the server still publishes it, and writes an append-only application audit event containing the operator, server identity, tool, arguments, result, and approval flag. Tool calls are never silently executed merely because an endpoint was discovered.

Outbound MCP requests require HTTPS and public DNS addresses. Non-public destinations and redirects are rejected. This is defense-in-depth, not a substitute for network-level egress controls or a full DNS-pinning proxy.

## Agent connection checks

Each Builder and Reviewer card has a **Test connection** action. It sends a minimal request through the configured adapter and reports whether the provider responds. The deterministic demo adapter is explicitly labeled as not AI; a successful real-provider check confirms connectivity only, not work quality. Real model calls require a server-side provider key. Configure one shared `SIGMA_MODEL_API_KEY` for both agents, or use separate `SIGMA_BUILDER_API_KEY` and `SIGMA_REVIEWER_API_KEY` values.

## Replaceable agents
Each role can use the deterministic demo adapter or an OpenAI-compatible chat-completions provider. The app includes presets for OpenAI, OpenRouter, Groq (free tier), Together AI, DeepSeek, Fireworks AI, Cerebras, and a custom compatible endpoint. Builder and Reviewer can use different providers and model IDs. Enter the exact model identifier published by the selected provider.

Real reasoning requires a provider API key on the server. The simplest setup is one shared `SIGMA_MODEL_API_KEY` for both Builder and Reviewer. Separate role-specific keys remain supported. Groq offers a rate-limited free developer tier: create a key in its console, set it as `SIGMA_MODEL_API_KEY` in Render, and select Groq with model `openai/gpt-oss-120b` for both roles. The free-tier key is a user-owned credential and is not bundled with Sigma. The app reports only whether each key exists; it never sends or returns key values to the browser. The preview does not currently offer in-app secret storage: add the value in the Render service's Environment settings, then use **Test real connection** in each role card. Saving a model selection alone does not activate real inference until its key exists and the connection test succeeds.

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
