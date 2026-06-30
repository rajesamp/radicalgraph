# Contracts — RadicalGraph (Phase 0 closeout)

**Branch**: `001-research-to-graph` | **Spec**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md)
**Status**: Design contracts only — interface shapes, not implementation. No code ships
until spec + plan are approved (Art. IV).

These contracts define the boundaries between RadicalGraph's components so each can be
built and tested independently. Schemas reference entities from
[../data-model.md](../data-model.md); security obligations reference the constitution.

| File | Defines | Key articles |
|---|---|---|
| [api.md](./api.md) | External web API for the PAIR loop (client ⇄ backend) | I, II, IV |
| [pipeline-services.md](./pipeline-services.md) | Internal engine interfaces: Intent, Possibility, Scorer, Research/Provenance, Export | I, II, V |
| [tool-broker.md](./tool-broker.md) | Tool-call/MCP governance contract | VIII, XII, XIV |

## Conventions

- Transport (external API): HTTPS/JSON; streaming via SSE where noted. Internal services:
  transport-agnostic (in-process or RPC) — the contract is the interface, not the wire.
- Every payload that contains text from research carries a `trust_tag`
  (`research_untrusted`) and is never interpreted as instruction (Art. VII).
- All mutating endpoints emit an `AuditEvent` (Art. X); all tool-affecting calls pass the
  tool-broker (Art. VIII).
- Errors use a common envelope: `{ "error": { "code": string, "message": string, "retryable": bool } }`.
- IDs are UUIDv4; timestamps UTC ISO-8601.

## Status of Phase-0 closeout

constitution ✅ · spec ✅ · clarify ✅ · plan ✅ · tasks ✅ · analyze ✅ · backlog ✅ ·
data-model ✅ · threat-model ✅ · supply-chain-policy ✅ · **contracts ✅ (this dir)**.
Phase 0 closes once clarify Q1–Q6 are resolved (see [../analyze.md](../analyze.md)).
