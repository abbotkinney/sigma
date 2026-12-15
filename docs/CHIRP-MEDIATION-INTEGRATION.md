# Sigma + CHIRP: Human-facing mediation and signal-language integration

**Status:** integration architecture; no CHIRP language model is trained or deployed by this document.  
**Canonical mediator:** `abbotkinney/sigma`  
**Signal-learning owners:** `abbotkinney/ghost-sdr` (`chirpOS/`) and `abbotkinney/rtt-ping` (`rf-engine/learning_mcp/`)

## Product rule

A person should have one front door: Sigma. The person states an outcome in ordinary language. Sigma owns the task contract, routes bounded work to specialist models and tools, collects evidence and artifacts, resolves disagreements through review, and returns one coherent result. The person should not have to manually coordinate a collection of unrelated AI chats.

Sigma remains a mediator, not a foundation model and not a radio decoder. Specialist models and protocol tools remain replaceable behind explicit contracts.

## What exists today

- Sigma has a mobile-friendly objective/task UI, Builder and Reviewer roles, replaceable OpenAI-compatible providers, bounded rounds/handoffs, task/event records, MCP discovery, and approval/audit controls.
- The default provider is a deterministic test fixture. It is not an AI model. Real reasoning requires configured provider credentials.
- The current UI is primarily task submission and task workspace, not yet a continuous conversational inbox that can maintain a long-running dialogue and route each turn.
- The current agent topology is Builder + Reviewer. It is not yet a general registry of eight independently addressable specialists with task-specific routing.
- Sigma's MCP client currently speaks remote Streamable HTTP. It does not launch local stdio MCP processes.
- PostgreSQL storage and a lease-based worker implementation exist in the repository, but the current `render.yaml` deploys the SQLite single-instance preview. Do not describe the live Render deployment as a multi-worker PostgreSQL deployment until it is actually configured and verified.

## CHIRP capabilities already present elsewhere

### Ghost-SDR / CHIRP OS

`chirpOS/` owns the signal-language research and interchange layer: symbol tables, adapters for Morse/AX.25/APRS/packet formats, the Ghost synthetic codec, native observation records, and provenance-preserving derivations. Its CHIRP Laboratory MCP document defines Ghost CHIRP, Human CHIRP, and Machine CHIRP as distinct semantic families.

The authoritative layout of the user's separate two-byte Machine CHIRP header is still not present in the canonical parser. The current parser intentionally refuses to guess it. Do not replace it with the RTT-Ping 25-byte MAC frame, Chirp Bridge 13-byte frame, RP13/RP13E formats, or the experimental RP13E R-LINK record.

### RTT-Ping

`rf-engine/learning_mcp/` already contains four stdio MCP servers:
- `encoder`: encodes an existing authenticated 25-byte RTT-Ping MAC frame using the canonical PHY.
- `decoder`: decodes complex64 IQ and reports accepted frames only after PHY detection and MAC authentication.
- `challenge`: performs reproducible synthetic modulation/channel/decode round trips and records evidence.
- `capture`: preserves receive-only IQ captures and derives normalized IQ for the decoder.

These are signal/PHY tools, not a trained natural-language model. The discovery tool detects candidate chirp-shaped waveforms; it does not identify arbitrary protocols or recover arbitrary messages.

## Target human-to-CHIRP and CHIRP-to-human flow

```text
Human text / later voice
        |
        v
Sigma conversation + immutable task/intent contract
        |
        v
Human-language interpretation specialist
        |
        v
Typed intent / semantic object + confidence + unresolved fields
        |
        v
Protocol-specific serializer or adapter
        |
        v
Machine CHIRP / Ghost CHIRP / supported human-radio format
        |
        v
RTT-Ping or another explicitly selected transport/PHY
```

The reverse path preserves the same boundaries:

```text
Captured bytes / IQ / received message
        |
        v
Original observation + provenance (never overwritten)
        |
        v
Signal detection and protocol-specific decoder
        |
        v
Validated frame / typed message / decode evidence
        |
        v
Language interpretation specialist
        |
        v
Human-readable explanation or optional speech output
        |
        v
Sigma presents one result, including uncertainty and evidence
```

## Non-negotiable boundaries

1. **The LLM interprets meaning; deterministic code owns bytes.** Models may propose a typed message, but schema validation and protocol-specific serializers produce the actual bytes.
2. **No guessed wire formats.** An unknown header, symbol, opcode, profile, or field remains unknown until an authoritative definition and golden vectors are supplied.
3. **Keep signal, protocol, and meaning separate.** IQ recognition is not message decoding; frame decoding is not semantic understanding; semantic understanding is not authorization to transmit.
4. **Preserve evidence.** Keep the original bytes/audio/IQ, hashes, source, timestamps when available, decoder/profile version, confidence, and each derivation. Never replace raw observations with model-generated text.
5. **Unknown is a valid result.** Low-confidence, malformed, unauthenticated, unsupported, or ambiguous input must be reported as such, not completed by hallucination.
6. **Human approval gates side effects.** No model may autonomously transmit, enroll devices, change radio configuration, or invoke other side-effecting tools.
7. **Respect format ownership.** RTT-Ping owns its 25-byte authenticated RF frame and PHY. Ghost-SDR owns CHIRP Laboratory research and semantic adapters. Sigma owns mediation and task state. RP13E remains its own protocol/federation owner.

## Model strategy

Do not begin by training a general LLM from scratch. First build a deterministic, testable translator around existing codecs and parsers, then collect a permissioned, provenance-labeled corpus of verified examples. Keep synthetic, captured, derived, human-authored, and unverified examples in separate provenance classes.

A later small task-specific fine-tune or classifier can help with profile selection, noisy transcription, intent extraction, and normalization. It must be evaluated against held-out examples and adversarial/unknown cases. It must not become the source of truth for binary serialization, authentication, protocol definitions, or transmit authorization.

## Integration sequence

1. Add Sigma's persistent conversation/session abstraction without changing the existing task-contract and event model.
2. Generalize the Builder/Reviewer pair into named specialist roles with explicit capabilities, budgets, and provider configuration; keep one Sigma-facing conversation.
3. Add a controlled adapter for local stdio MCP servers, or a separately deployed authenticated gateway. Do not expose arbitrary local processes as public HTTP endpoints.
4. Register the RTT-Ping encoder, decoder, challenge, capture, and discovery capabilities as distinct tools with read/write and approval classifications.
5. Expose Ghost-SDR's CHIRP adapters and provenance-aware interchange through a stable MCP/API boundary.
6. Implement typed human-intent-to-message and decoded-message-to-human translation with golden fixtures before any model training.
7. Add voice input/output only as replaceable speech adapters after text-based translation is reliable.
8. Only then evaluate whether a small fine-tune materially improves measured results.

## Definition of done for the first integrated slice

- A user submits one ordinary-language request to Sigma.
- Sigma routes it to the appropriate specialist without requiring the user to select or message multiple agents.
- A typed message is produced and validated against a named, versioned schema.
- The canonical serializer produces deterministic bytes; golden vectors match exactly.
- The reverse path decodes a fixture and explains it without changing the original evidence.
- Every step records agent/tool identity, schema/profile version, provenance, confidence, approval, and result.
- Unknown or invalid inputs remain unresolved and cannot trigger transmission.
- Automated tests pass. Hardware/over-the-air claims remain separate and require later real-world validation.

## Dictionary and governance ownership

- **Dechirping** owns the credited CHIRP dictionary, candidate research, source attribution, experiments, and raw evidence. Unverified complex candidates remain valid research records.
- **Oscar** evaluates dictionary provenance, schema completeness, evidence hashes, verification claims, and resource eligibility. Its result is an assessment, not permission.
- **Phonecian Supervisor** remains the sole authority for grants, leases, revocation, and privileged execution.
- **Venice Kernel** may later place and execute bounded work only after the relevant evidence and authorization gates have passed.

The dictionary and Oscar review contracts are documented in [Dechirping](https://github.com/abbotkinney/Dechirping/blob/main/research/DICTIONARY.md) and [Oscar](https://github.com/abbotkinney/oscar-resolve/blob/main/docs/CHIRP-DICTIONARY-REVIEW.md). The cross-project Kernel boundary is in [kernal/docs/CHIRP_DICTIONARY_INTEGRATION.md](https://github.com/abbotkinney/kernal/blob/main/docs/CHIRP_DICTIONARY_INTEGRATION.md).
