# Sigma

Sigma is not an AI model. It is a model-independent mediation runtime: the mirror between human intent and independent intelligence systems.

The human defines the objective. Sigma preserves that intent as a task contract, routes work to independent Builder and Reviewer agents, enforces bounded handoffs, records artifacts and findings, and decides when the task closes.

## Run
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn sigma.api:app --reload

Open http://127.0.0.1:8000. Built-in test agents run without API keys.

## Replaceable agents
Each role can use the deterministic test adapter or an OpenAI-compatible chat-completions provider. Provider credentials are read from server environment variables. A future native Sigma runtime can replace either adapter without changing the mediation protocol.

## MCP connections
Register MCP Streamable HTTP endpoints in Connections. Assign each endpoint to Builder, Reviewer, or both. Credentials are referenced by environment-variable name and are never stored in browser state. Sigma discovers tools and exposes only role-assigned tools to that agent.

## First version boundaries
This is a runnable prototype foundation. It includes a lightweight UI, task API, bounded orchestration, MCP HTTP client, provider adapters, SQLite records and tests. Before public deployment, add authentication, approval gates for consequential tools, SSRF protections, stronger audit storage and PostgreSQL/job-queue support. See docs/SECURITY.md.
