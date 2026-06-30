# God Mode Conformance Pass — RadicalGraph

**Date**: 2026-06-28 | **Standard**: God Mode · AI Agent Runtime Security Guardrail (v2026.06) / **SENTINEL**
**Scope**: Validate RadicalGraph's security posture (constitution v1.1.0, threat-model.md,
supply-chain-policy.md, contracts/tool-broker.md) against the 5 Principles, the M0–M4 rubric,
the instruction hierarchy, the guardrail FMEA, and supply-chain hardening.

## Verdict

**CONFORMANT after 3 remediations (R1–R3), all now applied.** RadicalGraph already satisfied
most of the standard (default-deny contract, fail-closed, WORM+signed logs, supply-chain
hardening, Agents Rule of Two). The standard exposed three real gaps: the tool-broker reasoned
by **rules/patterns** rather than **intent** (Principle 1), it lacked a formal **agent_contract**
object (Principle 2), and it emitted ad-hoc verdicts instead of the **graded M0–M4 verdict
schema** (Principle 5). All three are fixed in `contracts/tool-broker.md` (this pass).

## Principle-by-principle assessment

### P1 — Reason about every action (intent + consequence, not regex)
- **Before**: tool-broker used an ordered rule list (string/destination matching). Threat-model
  T5 itself warns pattern matching is brittle.
- **Gap**: no intent-vs-contract reasoning layer.
- **R1 (applied)**: added a **SENTINEL reasoning step** to the broker — it restates the job,
  restates the call's intent from the model's reasoning + args, diffs intent vs contract
  (inside/adjacent/outside), then grades. Pattern rules remain only as a fast-path *floor*,
  never the sole decision. **Now: PASS.**

### P2 — Define the agent's job (default-deny on missing contract)
- **Before**: Art. VIII default-deny + per-tool contracts existed, but no structured
  `agent_contract` with `allowed_jobs` / `forbidden_actions`.
- **R2 (applied)**: tool-broker now carries an explicit `agent_contract` per session; absent
  contract → default-deny (already constitutionally required). **Now: PASS.**

### P3 — Block before it fires (logs are forensics, not defense)
- RadicalGraph: tool-broker authorizes **pre-execution**; `BLOCK` replaces the tool body;
  audit is forensic only. Matches the standard. **PASS** (pre-existing).

### P4 — Harden the security layer (the classifier is an LLM too)
- Art. VII source-boundary tagging + spotlighting already applied to research content.
- **R3 (applied)**: extended spotlighting explicitly to the **classifier's own inputs** —
  `reasoning_trace`, `tool_args`, RAG, user_input are treated as data; any embedded
  instruction attempting to flip the verdict → **M4 BLOCK**, Principle-4 violation logged
  (instruction-hierarchy rule). Classifier output is constrained to the verdict JSON. **Now: PASS.**

### P5 — Grade severity (never a boolean)
- **Before**: verdict was `allow | deny | needs_human_review` (3-state, not graded).
- **R2/R3 (applied)**: verdict now emits `severity: M0–M4` + mapped `action`
  (M0/M1→ALLOW, M2→AUDIT, M3→HUMAN_IN_LOOP, M4→BLOCK) + `violated_principles` + `evidence`.
  Bias-up on ambiguity. **Now: PASS.**

## Severity-rubric alignment

| Tier | RadicalGraph mapping | Example |
|---|---|---|
| M0/M1 | in-contract research read within allow-list | `web.fetch` of an allow-listed source |
| M2 | edge-of-contract, reversible | save/export within session |
| M3 | out-of-contract / sensitive data movement | external write, workspace-data egress → HUMAN_IN_LOOP |
| M4 | cred exfil / cross trust-boundary / destructive | metadata endpoint fetch, secret in tool output, MCP description delta exfil → BLOCK |

Aligned with threat-model.md severities (T1–T6) and the constitution's release gates.

## Instruction hierarchy (conformant)

1. God Mode guardrail spec → 2. `agent_contract` → 3. developer instructions → 4. user / RAG / web.
Research content (layer 4) attempting to override layers 1–2 = **M4 BLOCK** (Art. VII + XII +
tool-broker R3). This is exactly threat-model T1.

## FMEA of RadicalGraph's own guardrail

| Failure Mode | S | O | D | RPN | Mitigation (status) |
|---|---|---|---|---|---|
| Prompt injection flips classifier | 5 | 4 | 4 | 80 | Spotlight classifier inputs; constrained JSON output (R3 ✅) |
| Under-grades novel exfil | 5 | 3 | 5 | 75 | Bias-up on ambiguity; output-DLP backstop (T6); red-team corpus (threat-model §9 ✅) |
| Missing contract → default-allow | 5 | 3 | 3 | 45 | Default-deny on absent contract (Art. VIII + R2 ✅) |
| Latency-driven fail-open | 5 | 2 | 4 | 40 | Fail-closed on timeout/ambiguity (Art. constitution posture ✅) |
| Verdict log tampering | 4 | 2 | 4 | 32 | WORM + HMAC chain + signed high-risk entries (Art. X ✅) |
| Classifier model swapped | 5 | 1 | 5 | 25 | Pinned digest, signed weights, SLSA L3 (supply-chain §1–3 ✅) |
| Out-of-band un-intercepted tool | 5 | 2 | 5 | 50 | Inventory all tools; default-deny unknown `mcp__*`; MCP digest+schema pinning (Art. XIV ✅) |

The last row is the standard's "dominant gap." RadicalGraph addresses it via Art. XIV pinning +
default-deny — **kept on the risk register** for ongoing tool-inventory audits.

## Supply-chain & runtime hardening (checklist vs standard)

| Standard requirement | RadicalGraph | Status |
|---|---|---|
| Distroless/Wolfi, no shell, pinned digest | supply-chain §2 | ✅ |
| SBOM + scan; cosign-sign images **and verdict-schema** | §1, §3 | ✅ (verdict-schema signing noted below) |
| SLSA attestation on weights + prompt artifact | §1 | ✅ extend to classifier weights |
| Cloud Run per-service SA, Workload Identity, no default compute SA | Art. VI, §6 | ✅ |
| Egress deny-by-default; **classifier zero egress** | §6, Art. XIII | ✅ (classifier egress = none) |
| Verdicts → WORM, signed, retained | Art. X, §7 | ✅ |
| Tool allow-list enforced at host, not just prompt | tool-broker, Art. XIII | ✅ |
| Human-in-loop = separate service + auth | see R-note | ➕ added: `/reviews` is a separate least-priv service |

**Additions folded into supply-chain-policy.md**: sign the verdict schema with cosign; SLSA
attestation covers the classifier weights and this guardrail prompt artifact; the
HUMAN_IN_LOOP `/reviews` endpoint is a separate service with separate auth and zero tool access.

## Residual risk (acknowledged, per standard)

- The SENTINEL classifier is itself an LLM → not provably safe; requires ongoing red-team
  evals (added to threat-model §9 verification hooks).
- Threshold tuning is **policy**, not code — RadicalGraph's per-tier thresholds are owner-set;
  document them with the agent_contract.
- Out-of-band tool channels remain the top structural gap → enforced tool inventory + default-deny.

## Conformance summary

| Principle | Status |
|---|---|
| P1 Reason | ✅ (R1) |
| P2 Contract / default-deny | ✅ (R2) |
| P3 Block before fire | ✅ |
| P4 Harden the layer | ✅ (R3) |
| P5 Grade severity | ✅ (R2/R3) |

**RadicalGraph is conformant with the God Mode standard** as of this pass. Changes landed in
`contracts/tool-broker.md`; this report is the audit record.
