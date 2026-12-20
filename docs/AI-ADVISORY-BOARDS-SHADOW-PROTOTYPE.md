# L-Web AI Advisory Boards — Shadow Prototype v0.1

**Status:** Implemented as an isolated Sigma module and unit-test specification on branch `feat/ai-advisory-council-shadow-v0.1`. Not yet wired into the Sigma web UI or deployed runtime. No real member session has been run.

## Why Sigma

Sigma already owns task contracts, bounded Builder/Reviewer mediation, replaceable OpenAI-compatible model adapters, and append-only task events. The council runner reuses those provider adapters and the event ledger. It does not create a second mediator.

## Boards and seats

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

Use `STRATEGY` or `ENGINEERING` for BOARD. Seat identifiers:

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

- Unit tests cover unique model configuration, missing-key fail-closed behavior, five independent positions, one challenge round, event persistence, and advisory-only authority.
- Authenticated HTTP routes are mounted in Sigma: GET /api/council/boards, POST /api/council/sessions, and GET /api/council/sessions/{task_id}. The mobile-friendly panel is available at /static/council.html.
- No model credentials were available to this implementation task; no real model calls or live board session are claimed.
- The seven-seat AI Resolution Board is not implemented by this module. It remains separate and inactive until its own authority charter is ratified and its membership, identity, quorum, voting, and owner-ratification controls are implemented.
- No provider diversity, accuracy, performance, cost, or consensus metric is claimed from this prototype.

## Next integration gates

1. Run tests in the Sigma repository CI.
2. Add an authenticated API route and UI panel that can start/read shadow sessions without exposing provider secrets.
3. Persist per-seat provider/model configuration server-side with explicit owner control.
4. Run the first session using genuinely distinct, configured models; record actual model/version and latency/cost.
5. Review the evidence and ratify or revise the board charter before any formal voting or resolution workflow.
