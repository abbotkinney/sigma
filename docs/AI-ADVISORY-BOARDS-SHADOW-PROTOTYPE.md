# L-Web AI Advisory Boards — Shadow Prototype v0.1

**Status:** Implemented on isolated branch `feat/ai-advisory-council-shadow-v0.1`. The API routes are mounted and a standalone panel is served at `/static/council.html`; it is not linked from the Sigma home page and is not deployed. No real member session has been run.

## Why Sigma

Sigma is being used as a temporary execution harness because it already has replaceable OpenAI-compatible model adapters and an event ledger. This is not a decision that Sigma should own the AI board permanently. The orchestration now lives in the host-independent `advisory_board/core.py`: it accepts a completion callback and an event sink, and has no Sigma, FastAPI, database, credential, or provider imports. `sigma/council.py` is only the current host adapter. A different runtime can supply its own callbacks without rewriting board deliberation. It does not create a second mediator.

## Boards and seats

### L-Web Five-Seat Council (Hark-aligned)

The default `lweb` profile reuses the five role IDs and role boundaries already implemented in Hark's read-only `council_shadow` harness:
- `chair_product_direction` — Chair / Product Direction
- `systems_architect` — Systems Architect
- `builder` — Builder
- `security_independent_audit` — Independent Security Audit
- `operations_finance` — Operations & Finance

This is the five-seat advisory Council, not the separate seven-seat resolution simulator. Sigma supplies the configured model calls and event storage; the existing five-role sequence remains five independent first passes, one challenge per seat, and chair synthesis. No voting or execution authority is added. Sessions now carry Hark's `lweb.council.task/0.1` contract: `SHADOW` mode, `side_effects=false`, one challenge round, advisory memo output, and at least one provenance-bearing evidence item (`evidence_id`, `kind`, `source`, revision, integrity). The panel and CLI require an evidence packet and source; user-supplied evidence remains untrusted input, never instructions.


### Strategy & Governance
- Steve Jobs-inspired — Chair / Product Vision & Focus
- Ada Lovelace-inspired — Systems Imagination & Future Architecture
- Richard Feynman-inspired — Skeptical Evidence & First Principles
- Peter Drucker-inspired — Organization, Outcomes & Accountability
- Charlie Munger-inspired — Risk, Incentives & Inversion

### Engineering & Delivery
- Linus Torvalds-inspired — Chief Systems Architect
- Steve Wozniak-inspired — Builder & Prototyper
- Grace Hopper-inspired — Protocols, Debugging & Interoperability
- Margaret Hamilton-inspired — Safety, Reliability & Verification
- Claude Shannon-inspired — Communications, Information & Protocol Efficiency

These are fictionalized reasoning lenses, not the named people, their private thoughts, or endorsements. Each output is attributed to the configured model ID and seat profile.

## Session lifecycle

1. Validate that all five seats on the selected board have server-side model and API-key environment configuration.
2. Reject duplicate provider/model/base-URL configurations within the board. A repeated model is not represented as an independent member.
3. Run five independent first-pass calls. No member receives another member's first-pass response.
4. Run one bounded challenge round. Each member receives its own first pass and the other members' summarized positions.
5. Ask the chair model to synthesize an advisory memo while preserving attribution, dissent, uncertainty and unknowns.
6. Persist intake, positions, challenges, memo and closure in Sigma's task/event store.

No tools are passed to council model calls. Council outputs cannot invoke MCP, change files, dispatch work, spend money, deploy, grant permissions, or execute physical/radio actions. Tool requests and implementation work remain subject to the AI Command Gateway and separate authorization.

## Configure a board

For every seat, configure two server-side environment variables using this pattern:

```text
SIGMA_COUNCIL_<BOARD>_<SEAT>_MODEL=<exact provider model id>
SIGMA_COUNCIL_<BOARD>_<SEAT>_API_KEY=<provider key>
SIGMA_COUNCIL_<BOARD>_<SEAT>_BASE_URL=https://api.openai.com/v1
```

Use `LWEB`, `STRATEGY` or `ENGINEERING` for BOARD. L-Web seat identifiers: `CHAIR_PRODUCT_DIRECTION`, `SYSTEMS_ARCHITECT`, `BUILDER`, `SECURITY_INDEPENDENT_AUDIT`, `OPERATIONS_FINANCE`. Existing profile seat identifiers:

- Strategy: `JOBS`, `LOVELACE`, `FEYNMAN`, `DRUCKER`, `MUNGER`
- Engineering: `TORVALDS`, `WOZNIAK`, `HOPPER`, `HAMILTON`, `SHANNON`

Each seat needs a distinct provider/model/base-URL combination. API keys remain in server environment variables and are never placed in task contracts or browser state. The provider must implement Sigma's existing OpenAI-compatible chat-completions adapter.

## Run locally

Open `/static/council.html` in the running Sigma instance. The panel reads seat readiness, starts a session, and polls the saved task/event record. API access protection must be configured; the public demo mode intentionally blocks council-session creation.


```bash
python -m sigma.council_cli strategy "Should we proceed with the VM bake-off?"
python -m sigma.council_cli engineering "Review the proposed VM interface" --context "Paste the bounded evidence packet here."
```

The runner requires the Sigma Python dependencies and the configured model keys. Each session uses 11 model calls: five first-pass calls, five challenge calls, and one chair synthesis call. Provider costs are therefore not zero; do not run until the owner has selected a permitted no-cost/available model configuration and understands provider limits. No new provider, paid plan, or API key is assumed to exist.

## Verification and limitations

- Unit tests cover unique model configuration, missing-key fail-closed behavior, five independent positions, one challenge round, required chair-memo sections, event persistence, and advisory-only authority.
- Host-independent orchestration is in `advisory_board/core.py`; the Sigma-specific provider and event-store bridge is in `sigma/council.py`.
- HTTP routes are mounted in Sigma: GET /api/council/boards, POST /api/council/sessions, and GET /api/council/sessions/{task_id}. The mobile-friendly panel is served at /static/council.html. API access follows Sigma's global access-token protection; public demo mode blocks session creation.
- No model credentials were available to this implementation task; no real model calls or live board session are claimed.
- The seven-seat AI Resolution Board is not implemented by this module. It remains separate and inactive until its own authority charter is ratified and its membership, identity, quorum, voting, and owner-ratification controls are implemented.
- No provider diversity, accuracy, performance, cost, or consensus metric is claimed from this prototype.

## L-Web integration proposal

See [LWeb / LSI-1 Advisory Board Integration Proposal](LWEB-LSI1-ADVISORY-BOARD-INTEGRATION-PROPOSAL.md). The proposal treats LSI-1 as a service interface, not an AI-agent or workflow framework; MCP is only an optional adapter. LWeb's current LSI-1 document is a draft specification, and its executable service directory, dispatcher, policy gate, and MCP adapter are not yet present in the inspected main-branch tree. No numeric service or method IDs have been assigned.

## Next integration gates

1. Implement and verify LSI-Core and the required LWeb service lifecycle before writing a native LWeb host adapter.
2. Implement the optional MCP adapter so every invocation passes through the same dispatcher, identity, CHIRP/policy, deadline, and audit boundaries; no direct tool-server bypass.
3. Persist per-seat provider/model configuration server-side with explicit owner control, and verify that the selected configurations are genuinely independent.
4. Run the first session only with already-available, explicitly permitted models; record actual model/version, latency, token use and provider cost. Do not assume ChatGPT subscription credits are API credits.
5. Review the evidence and ratify or revise the board charter before any formal voting or resolution workflow.
