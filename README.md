# Sigma

Sigma is not an AI model. It is a model-independent mediation runtime: the mirror between human intent and independent intelligence systems.

The human defines the objective. Sigma preserves that intent as a task contract, routes work to independent Builder and Reviewer agents, enforces bounded handoffs, records artifacts and findings, and decides when the task closes.

## Run
```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn sigma.api:app --reload
``
Open http://127.0.0.1:8000. Built-in test agents run without API keys.

## Preloaded MCP connections
On first launch Sigma seeds a small public MCP starter set:
- Context7 (Upstash): programming-library documentation.
- DeepWiki (Cognition): public repository research.
- Microsoft Learn (Microsoft): official technical documentation.

These are candidates, not assumed-live connections. The UI identifies the listed operator and purpose, then shows the server-reported name/version, tool names, and handshake status only after a successful MCP initialize + tools/list request. Public endpoints may be rate-limited, change, or become unavailable. Users can remove any entry with × and add it again or register a custom Streamable HTTP endpoint.

Custom credentials are referenced by server environment-variable name and are never stored in browser state. The UI keeps operator identity separate from the server's self-reported MCP identity.

## Replaceable agents
Each role can use the deterministic test adapter or an OpenAI-compatible chat-completions provider. Provider credentials are read from server environment variables. A future native Sigma runtime can replace either adapter without changing the mediation protocol.

## Security boundary
Only use public endpoints you trust. MCP servers receive the prompts and tool arguments routed to them. Tool descriptions and results are untrusted input. The current preview has basic access-code protection, but it is not a hardened multi-tenant service; before unrestricted public use, add stronger SSRF defenses, per-user isolation, approval gates for consequential tools, audit retention and PostgreSQL/job-queue support. See docs/SECURITY.md.
