# Sigma protocol v1

The human owns intent and scope. Sigma owns task state, routing, handoff accounting, permissions and closure. Agent outputs are proposals and evidence; agents cannot alter the original contract or execution limits.

A task contract preserves original intent, constraints, acceptance criteria, maximum handoffs, maximum rounds and human-approval policy.

Message classes are INTAKE, ROUTED, ARTIFACT, REVIEW, HANDOFF, MCP_TOOL_CALL and CLOSED.

Builder returns ARTIFACT_READY with a concrete artifact or BLOCKED. Reviewer returns VERIFIED/PASS, REVISION_REQUIRED, or BLOCKED. Reviewer evaluates against the original contract and does not modify the artifact.

Initial dispatch is not a handoff. Every reviewer-to-builder repair transfer consumes one handoff. The mediator checks limits before transfer. A task completes only when the reviewer returns VERIFIED and PASS. A model saying it is done is not sufficient.

Terminal states: COMPLETED means acceptance criteria passed review; REJECTED means the configured budget was exhausted without acceptance; BLOCKED means execution could not safely proceed.

Provider adapters implement complete(role, messages, tools). A future native Sigma runtime can replace the test or OpenAI-compatible adapter without changing the contract or orchestration engine.
