# LWeb / LSI-1 advisory-board integration proposal

**Status:** Proposal only. No LSI service IDs, method IDs, permission IDs, descriptors, adapters, or LWeb runtime behavior are assigned or claimed implemented by this document.

## Decision

Keep the advisory-board deliberation engine host-independent. Sigma remains an optional development/test host, not the system of record or required runtime. The eventual LWeb integration should expose the board as a service through LSI-1, with MCP as one optional AI-facing adapter profile. It must not turn LSI-1 into an AI-agent framework or a second workflow engine.

## What exists today

The LWeb main branch contains `docs/LSI-1-SERVICE-INTERFACE.md`, marked **Draft specification, revision 1.0-draft**. It defines service discovery, descriptors, invocation semantics, transport adapters, CHIRP/policy separation, and execution receipts. Its non-goals explicitly exclude a general-purpose workflow engine or AI agent protocol.

The LSI-1 document names MCP as an optional adapter: tools map to methods, resources map to object/resource references, and prompts are optional templates. It explicitly says tool discovery does not imply permission to call a tool.

The LWeb repository tree currently contains the LSI-1 specification document but no executable LSI descriptor parser, Service Directory, RPC Dispatcher, policy-gate implementation, or MCP adapter. The LSI-1 spec itself lists those as implementation work. Therefore this proposal does **not** claim the board can already be registered or invoked through LWeb.

## Proposed service surface

Proposed service name: `lweb.ai.advisory-board`.

Do not allocate numeric IDs until the LWeb service registry and descriptor tooling are implemented and the owner accepts a registry entry. These are semantic method names for discussion, not LSI numeric method assignments.

| Proposed method | Intended behavior | Proposed semantics |
|---|---|---|
| `list_profiles` | List available board profiles and seat roles | READ_ONLY |
| `create_session` | Start one bounded advisory session from a question and evidence packet | SENSITIVE; bounded request and deadline |
| `get_session` | Read the session state and completed advisory memo | READ_ONLY; SENSITIVE |
| `observe_session` | Subscribe to session progress events, where supported | STREAM_SERVER; SENSITIVE |

The five-seat Strategy & Governance Board and five-seat Engineering & Delivery Board are profiles, not separate authorities. A session consists of five independent first-pass responses, one challenge round, and a chair synthesis. The expected 11 model calls are a current prototype detail, not an LSI wire requirement.

The service must return a durable task/reference identifier for a queued or accepted session and a typed result when complete. It must distinguish QUEUED, RUNNING, COMPLETED, BLOCKED, and EXPIRED outcomes. It must never report completion before the chair memo has passed schema validation and the session record has been durably stored.

## Authority and security boundaries

1. **Advisory only.** The board can inspect evidence and recommend PROCEED, REVISE, or HOLD. It cannot vote a binding resolution, execute a plan, modify repositories, merge code, deploy services, spend money, grant permissions, or invoke physical/radio actions.
2. **Human decision remains external.** A human owner decides whether to accept the memo. Any later action is a separate invocation against the relevant service and must pass that service's own policy and approval gates.
3. **No MCP bypass.** If an MCP adapter is added, every tool call must route through the same LSI dispatcher, caller identity, CHIRP/policy decision, deadline, and audit path. Direct model-provider or tool-server access must not bypass the policy gate.
4. **Discovery is not authorization.** A listed board profile, discovered provider, MCP tool, or descriptor is not permission to invoke it. LSI permission IDs remain policy lookup references, not bearer tokens.
5. **Provider credentials stay server-side.** LSI descriptors and browser-visible responses must not contain API keys, tokens, or provider secrets.
6. **Untrusted evidence.** User context, repository files, web pages, and member responses are data, not instructions. Member prompts must not expose tools or side-effect capabilities.
7. **Auditable but not self-validating.** Store request correlation, board/profile version, model/provider identifiers, per-seat positions, challenge outputs, memo digest, outcome, and timestamps. Avoid copying sensitive context into public receipts; use bounded protected storage and content digests. A receipt records what a provider claims occurred, not proof that its recommendation is correct.
8. **No protocol changes.** The board integration must not allocate RP-13/RP-13E opcodes or reinterpret existing frames. Transport mapping belongs in an explicit adapter.

## Portability boundary

The portable core accepts:
- a completion callback for one configured member;
- a structured member profile;
- a bounded question and context packet;
- an event sink for progress records.

It does not own credentials, provider SDKs, network transports, database connections, LSI descriptors, or UI. Sigma currently supplies provider completion and event persistence through `sigma/council.py`. A future LWeb host adapter should implement the same narrow callbacks using the actual LSI service lifecycle and audit interfaces once those exist.

Do not copy Sigma's SQLite task store or FastAPI routes into LWeb. Do not couple the portable core to LSI binary layouts. Keep LSI encoding and policy in the LWeb adapter boundary.

## Implementation gates

1. **Specification gate:** owner accepts the board service semantics and versioning; numeric service/method/permission IDs remain unassigned until registry rules are available.
2. **LSI-core gate:** LWeb implements and tests descriptor parsing, directory lookup, dispatcher lifecycle, schema validation, typed outcomes, and audit receipt handling.
3. **Policy gate:** CHIRP/policy can authorize a caller to create/read/observe sessions without granting authority to execute unrelated actions.
4. **MCP gate:** MCP tool discovery and invocation map to LSI methods and cannot bypass the dispatcher or policy.
5. **Host-adapter gate:** add a thin LWeb adapter without changing the portable deliberation core or existing RP-13/RP-13E implementations.
6. **Conformance gate:** test native and MCP invocation against the same service fixtures, including denied calls, expired deadlines, malformed inputs, interrupted sessions, replay/idempotency behavior, and receipt binding.
7. **Independent review gate:** have a different reviewer inspect the exact implementation head and its evidence before it is called verified.

## Current limitations

- No real board session has been run; model credentials are not configured.
- The current Sigma host uses its own provider adapter and task/event store, not LSI-1.
- LSI-1 remains a draft specification and its executable service infrastructure is not present in the current LWeb main tree.
- The separate seven-seat Resolution Board remains unimplemented and must not be inferred from the two five-seat advisory profiles.
- This document is a proposal, not an accepted LWeb architecture decision.
