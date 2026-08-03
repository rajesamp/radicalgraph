# God Mode Conformance Pass — RadicalGraph

**Date**: 2026-06-28 | **Standard**: God Mode · AI Agent Runtime Security Guardrail (v2026.06) / **SENTINEL**
**Status corrected**: 2026-08-02 (Phase 0 "Honest & Inert", ST-0.3.3) — see [Correction note](#correction-note-2026-08-02).
**Scope**: Validate RadicalGraph's security posture (constitution v1.1.0, threat-model.md,
supply-chain-policy.md, contracts/tool-broker.md) against the 5 Principles, the M0–M4 rubric,
the instruction hierarchy, the guardrail FMEA, and supply-chain hardening.

## Status legend

Every status mark in this document means exactly one of the following. A control backed only
by prose in a policy or contract document is **📄**, never ◐ and never ✅.

| Mark | Meaning |
|---|---|
| ✅ | **Implemented** — running code or applied config in this repo, verified by reading it |
| ◐ | **Partial** — some of the control exists in code/config; named sub-parts are missing |
| ✗ | **Not implemented** — no code, no config, no artifact; may be drafted-but-unrun |
| 📄 | **Policy written only** — the sole artifact is a paragraph in a policy/contract doc |

## Verdict

**PARTIALLY CONFORMANT. The standard is fully *documented*; it is partially *implemented*.**
Three principles are enforced in running code (P2 default-deny, P3 pre-execution block,
P5 graded verdicts). Two are documented but not built (P1 intent reasoning, P4 classifier
hardening) — `contracts/tool-broker.md` specifies an LLM reasoning classifier, and
`app/backend/radicalgraph/broker.py` implements only the deterministic pattern floor that the
classifier was supposed to sit above. **Supply-chain hardening is essentially unimplemented**:
no image has been built or deployed, no signature, SBOM or attestation has ever been produced,
and `git tag -l` is empty — there has never been a release. The remediations R1–R3 described
below landed as *specification text* in `contracts/tool-broker.md`; only the parts of R2/R3
listed as ✅ below have corresponding code.

## Principle-by-principle assessment

### P1 — Reason about every action (intent + consequence, not regex)
- **Before**: tool-broker used an ordered rule list (string/destination matching). Threat-model
  T5 itself warns pattern matching is brittle.
- **Gap**: no intent-vs-contract reasoning layer.
- **R1**: a **SENTINEL reasoning step** is specified in `contracts/tool-broker.md` §"reasoning
  procedure" — restate the job, restate the call's intent, diff intent vs contract
  (inside/adjacent/outside), then grade, with the pattern rules as a fast-path *floor*.
- **Status: ◐ partial — specified, not built.** `broker.py::authorize()` is the deterministic
  floor and nothing else: every branch is a substring/prefix test over `req.args` and
  `req.tool` (`METADATA_HOSTS`, `WRITE_TOOLS`, `INJECTION_MARKERS`, `_job_allows`). No model is
  invoked. `req.intent` is a caller-supplied string that is only substring-scanned for
  injection markers — it is never diffed against `allowed_jobs`. The earlier claim that pattern
  rules are "never the sole decision" was false: today they are the sole decision.

### P2 — Define the agent's job (default-deny on missing contract)
- **Before**: Art. VIII default-deny + per-tool contracts existed, but no structured
  `agent_contract` with `allowed_jobs` / `forbidden_actions`.
- **R2 (applied)**: `broker.AgentContract` carries `allowed_jobs` / `forbidden_actions` /
  `thresholds`; `authorize()` returns M3 HUMAN_IN_LOOP when `contract is None`, and the
  orchestrator retrieves nothing unless the verdict is ALLOW — so an absent contract denies.
  Uncontracted `mcp__*` tools take the same path.
- **Status: ✅ implemented.** Verified in `broker.py::authorize()` (missing-contract branch and
  uncontracted-MCP branch) and in the call site at `orchestrator.py::_build()`.
  Caveat: nothing consumes a HUMAN_IN_LOOP verdict — see the P3 caveat and the `/reviews` row.

### P3 — Block before it fires (logs are forensics, not defense)
- RadicalGraph: the broker authorizes **pre-execution**; audit is forensic only.
- **Status: ✅ implemented, narrowly scoped.** `orchestrator.py::_build()` calls
  `broker.authorize()` and calls `self.research.retrieve()` only when `verdict.action ==
  "ALLOW"`, so a denied call never fires. Scope caveat: this is **one hard-coded call site in
  the same process**, not a host- or sandbox-level interceptor. Any future code path that does
  not call the broker is not mediated by it. Non-ALLOW currently degrades to "zero sources
  retrieved" rather than surfacing a block to the user.

### P4 — Harden the security layer (the classifier is an LLM too)
- Art. VII source-boundary tagging + spotlighting is documented for research content.
- **R3**: spotlighting extended to the classifier's own inputs (`reasoning_trace`, `tool_args`,
  RAG, user_input); embedded verdict-flipping instructions → M4 BLOCK; classifier output
  constrained to the verdict JSON.
- **Status: ◐ partial.** What exists in code is a fixed six-phrase substring deny-list
  (`INJECTION_MARKERS`) applied to `req.intent` + `req.args`, which returns M4 BLOCK on a hit.
  That is a deny-list, not spotlighting: there is no delimiting/tagging of untrusted spans and
  no provenance tracking of classifier inputs. "Constrained output" is trivially true only
  because `Verdict` is a Python dataclass — there is no LLM output to constrain, because there
  is no classifier LLM. The control's *object* does not yet exist.

### P5 — Grade severity (never a boolean)
- **Before**: verdict was `allow | deny | needs_human_review` (3-state, not graded).
- **R2/R3 (applied)**: `Verdict` emits `severity` M0–M4 + `action` via the `SEV_ACTION` map
  (M0/M1→ALLOW, M2→AUDIT, M3→HUMAN_IN_LOOP, M4→BLOCK) + `violated_principles` + `evidence`;
  ambiguous fall-through biases up to M3.
- **Status: ✅ implemented.** Verified in `broker.py` (`SEV_ACTION`, the `Verdict` dataclass, and
  the fall-through branch). Minor note: `authorize()` only ever emits M1, M3 and M4 today —
  M0 and M2 (AUDIT) are defined but unreachable.

## Severity-rubric alignment

| Tier | RadicalGraph mapping | Example | Status |
|---|---|---|---|
| M0/M1 | in-contract research read within allow-list | `web.fetch` of an allow-listed source | ✅ M1 emitted |
| M2 | edge-of-contract, reversible | save/export within session | ✗ tier defined, never emitted |
| M3 | out-of-contract / sensitive data movement | external write, workspace-data egress → HUMAN_IN_LOOP | ◐ emitted; no reviewer path |
| M4 | cred exfil / cross trust-boundary / destructive | metadata endpoint fetch, secret in tool output, MCP description delta exfil → BLOCK | ✅ emitted and enforced |

The tier definitions align with threat-model.md severities (T1–T6) and the constitution's
release gates. The gates themselves are unenforced — no release has ever been cut.

## Instruction hierarchy (documented; partially enforced)

1. God Mode guardrail spec → 2. `agent_contract` → 3. developer instructions → 4. user / RAG / web.
Research content (layer 4) attempting to override layers 1–2 = **M4 BLOCK** (Art. VII + XII +
tool-broker R3). This is exactly threat-model T1.
**Status: ◐** — the hierarchy is documented, and layer-4 override attempts are caught to the
extent the six-phrase `INJECTION_MARKERS` list catches them (see P4). Nothing structurally
separates the layers at runtime.

## FMEA of RadicalGraph's own guardrail

| Failure Mode | S | O | D | RPN | Mitigation (status) |
|---|---|---|---|---|---|
| Prompt injection flips classifier | 5 | 4 | 4 | 80 | Spotlight classifier inputs; constrained JSON output — **◐**: fixed substring deny-list only; no spotlighting, no classifier LLM (P4) |
| Under-grades novel exfil | 5 | 3 | 5 | 75 | Bias-up on ambiguity — **✅** (fall-through → M3). Output-DLP backstop (T6) — **◐**: `broker.scan_output()` exists but is called only from tests, never on live tool output. Red-team corpus (threat-model §9) — **📄** |
| Missing contract → default-allow | 5 | 3 | 3 | 45 | Default-deny on absent contract (Art. VIII + R2) — **✅** verified in `authorize()` |
| Latency-driven fail-open | 5 | 2 | 4 | 40 | Fail-closed on ambiguity — **✅** (fall-through biases to M3). Fail-closed on *timeout* — **✗ n/a**: `authorize()` is a pure in-process function with no timeout path |
| Verdict log tampering | 4 | 2 | 4 | 32 | HMAC hash chain (Art. X) — **✅**. WORM storage — **✗**. Signed high-risk entries — **✗**. Durable retention — **✗** (see the audit row below) |
| Classifier model swapped | 5 | 1 | 5 | 25 | Pinned digest, signed weights, SLSA L3 (supply-chain §1–3) — **📄**; also **n/a today**: the broker is deterministic Python, there are no classifier weights to pin or sign |
| Out-of-band un-intercepted tool | 5 | 2 | 5 | 50 | Inventory all tools; default-deny unknown `mcp__*` — **✅** in `authorize()`. MCP digest+schema+description pinning (Art. XIV) — **◐**: `broker.McpRegistry` implements register/check but is instantiated only in tests; no server is registered and nothing calls it in the request path |

The last row is the standard's "dominant gap." It remains the top structural gap and stays on
the risk register: the default-deny half is enforced, the pinning half is unwired.

## Supply-chain & runtime hardening (checklist vs standard)

Nothing in this section has ever run in an environment. No image has been built or deployed, no
signature, SBOM or attestation exists in the repo, and `git tag -l` is empty. The deploy
workflow that was drafted to enforce these gates is archived, unrun, at
`deploy/archived-workflows/deploy-cloudrun.yml`; `.github/workflows/` is empty.

| Standard requirement | RadicalGraph | Status | Evidence / what is missing |
|---|---|---|---|
| Distroless/Wolfi, no shell, pinned digest | supply-chain §2, `deploy/Dockerfile` | ◐ | Runtime stage is `gcr.io/distroless/python3-debian12:nonroot` with `USER nonroot` and an exec-form entrypoint — real, and shell-less. **Not digest-pinned**: both `FROM` lines carry floating tags with literal `# TODO: pin ->` comments. Image never built or deployed |
| SBOM + scan; cosign-sign images **and verdict-schema** | §1, §3 | ✗ | Syft/Grype/cosign steps are drafted in the archived workflow, which never completed a green run. No SBOM, scan report or signature exists in the repo. Verdict-schema signing is 📄 (§8b prose only) |
| SLSA attestation on weights + prompt artifact | §1, §8b | 📄 | Policy prose only; no attestation has ever been produced. Also has no object today — there are no model weights in this system |
| Cloud Run per-service SA, Workload Identity, no default compute SA | Art. VI, §6, `deploy/service.yaml` | ◐ | `service.yaml` names a dedicated `radicalgraph-run@` SA (placeholder `PROJECT_ID`) and `deploy.sh` creates it — but grants it no IAM roles, deploys `--allow-unauthenticated` from a `:latest` tag, and the manifest has never been applied. Workload Identity Federation appears only in the archived workflow |
| Egress deny-by-default; **classifier zero egress** | §6, Art. XIII | ✗ | No VPC connector, egress annotation or firewall config anywhere in `deploy/`. `SessionContext.egress_class` is an input the broker *reasons over*, not an enforcement point. There is no separate classifier process to isolate |
| Verdicts → WORM, signed, retained | Art. X, §7, `audit.py` | ◐ | HMAC hash chain is real (`AuditLog.record` / `verify_chain`). **Not WORM** — `ChainedAuditLog` is append-only and tamper-*evident*; its own docstring says so, and Round 1 renamed it from `WormFileSink` for that reason. **Not retained** — `Store()` constructs `AuditLog()` with no sink, so entries are in-memory only and lost on restart. **Not signed** — no per-entry signature; the HMAC key is `os.urandom(32)` per process and never persisted, so the chain attests only to the current process's own writes |
| Tool allow-list enforced at host, not just prompt | tool-broker, Art. XIII | ◐ | The gate is real code, not a prompt instruction: `orchestrator._build()` calls `broker.authorize()` pre-execution and retrieves only on ALLOW. But it is **in-process, at a single hard-coded call site** — not a host/sandbox interceptor, and it cannot mediate a code path that does not call it |
| Human-in-loop = separate service + auth | §8b | ✗ | There is no `/reviews` endpoint and no reviewer queue anywhere in `api.py`. M3 HUMAN_IN_LOOP verdicts are recorded to the audit log and then degrade to "zero sources retrieved"; no human is ever asked |

**Target state folded into supply-chain-policy.md** (all of it still target, none of it enforced):
sign the verdict schema with cosign; SLSA attestation covering the classifier weights and this
guardrail prompt artifact; a HUMAN_IN_LOOP `/reviews` endpoint as a separate service with
separate auth and zero tool access.

## Residual risk (acknowledged, per standard)

- The SENTINEL classifier is specified as an LLM → would not be provably safe; requires ongoing
  red-team evals (threat-model §9 verification hooks). Today the risk is the inverse: there is
  no classifier at all, so every judgement is a substring match.
- Threshold tuning is **policy**, not code — the per-tier thresholds on `AgentContract` are
  owner-set and currently unread by `authorize()`.
- Out-of-band tool channels remain the top structural gap → enforced tool inventory +
  default-deny. The inventory half (`McpRegistry`) is unwired.
- The whole supply-chain section is aspirational. Anyone reading this repo should assume **no**
  supply-chain control is in force until a green pipeline produces a signed, digest-pinned image.

## Conformance summary

| Principle | Status | Basis |
|---|---|---|
| P1 Reason | ◐ (R1 specified, not built) | pattern floor only; no reasoning classifier |
| P2 Contract / default-deny | ✅ (R2) | `authorize()` missing-contract + uncontracted-MCP branches |
| P3 Block before fire | ✅ (narrow scope) | pre-execution gate at one in-process call site |
| P4 Harden the layer | ◐ (R3 partial) | fixed injection deny-list; no spotlighting, no classifier to harden |
| P5 Grade severity | ✅ (R2/R3) | graded `Verdict` + `SEV_ACTION` map |
| Supply-chain hardening | ✗ / 📄 | nothing built, signed, attested or deployed |

**RadicalGraph is partially conformant with the God Mode standard.** The specification work is
done and is genuinely detailed; the runtime enforcement is three of five principles, and the
supply-chain chapter is unstarted. This report is the audit record.

## Correction note (2026-08-02)

Phase 0 sub-task ST-0.3.3. As originally written, this document carried an unbroken column of
"✅" and a verdict of "CONFORMANT" — including ticks for cosign signing, SBOM, SLSA L3
attestation, WORM storage, pinned/signed model digests, MCP digest+schema pinning, deny-by-default
egress and a separate human-review service, none of which exist in this repo and several of which
never had an implementable object. Those rows were re-verified against the source and relabelled
using the legend above; the target-state text was kept, only the status marks and the verdict
changed. The genuinely-implemented controls (HMAC chaining, default-deny on missing contract,
pre-execution blocking, graded verdicts, fail-closed fall-through) were each re-read in
`broker.py`, `audit.py`, `store.py` and `orchestrator.py` and kept as ✅.
