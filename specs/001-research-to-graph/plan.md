# Implementation Plan: Prompt-to-Research Idea Exploration (PAIR Loop)

**Branch**: `001-research-to-graph` | **Spec**: [spec.md](./spec.md) | **Date**: 2026-06-27
**Status**: Draft — implementation MUST NOT begin until this plan and the spec are approved.

## Summary

RadicalGraph is a web app that runs the **PAIR loop** — Prompt → Analyze → Iterate →
Refine — over a research-to-spec pipeline. A user prompt is anchored into intent +
keywords, expanded into a researched concept graph (first ring = adjacent, second ring =
surprising/underexplored), steered by the user, and refined into Spec Kit-ready exports.
The architecture keeps research content untrusted throughout and gates every tool call
and deploy behind explicit policy, honoring constitution Articles VI–XI.

## Technical Context

- **Surface**: Web UI, desktop-first three-panel layout (left controls · center graph canvas · right evidence) with a bottom tray (saved paths / compare / export queue).
- **Core engine**: PAIR pipeline — Prompt intake → Intent anchoring → Research retrieval → Possibility expansion → Graph synthesis → User steering → Spec export.
- **Grounding**: LLM reasoning combined with retrieval; every edge sourced or hypothesis-labeled (Article II).
- **State**: Per-project graph with versioning and provenance; MVP may be session-local (clarify Q6).
- **Out of scope (v1)**: accounts, team collaboration, billing, plugin marketplace, autonomous external writes.
- **Open decisions feeding this plan**: clarify Q1 (domain), Q2 (sources), Q3 (intent gate), Q5 (platform), Q6 (auth). Plan proceeds on the recommended defaults.

## Constitution Gate (re-checked before planning)

| Article | Gate status | Mechanism in this plan |
|---|---|---|
| I. Intent Before Expansion | PASS | Intent-approval step (Q3 default A) precedes the expansion stage. |
| II. Research Before Claims | PASS | Provenance attached in Graph Synthesis; claim classifier in Research service. |
| III. Graph as Reasoning Surface | PASS | Graph service exposes rationale/confidence/evidence per edge. |
| IV. Spec-Driven Output | PASS | Export service emits reviewed artifacts; no code-gen without approved spec. |
| V. Simplicity First | PASS | Monolithic-ish MVP; microservice split deferred until loop is stable. |
| VI. Least Privilege | PASS | Dedicated service accounts per domain; no default compute SAs. |
| VII. Untrusted Input | PASS | Source-boundary tagging + spotlighting in Research/Policy layer. |
| VIII. Tool Contract | PASS | Default-deny tool broker; external writes need approval. |
| IX. Supply Chain | PASS | Distroless/Wolfi + digest pinning + SBOM + cosign + SLSA + CI gates. |
| X. Audit | PASS | Append-only/WORM audit sink on every policy verdict & export. |
| XI. Privacy | PASS | Workspace/research data separation; delete + opt-out. |

**No deviations requiring a documented exception.**

## Architecture

### Logical components

1. **Web UI** — prompt input, research controls, graph canvas, evidence panel, export preview, bottom tray. Renders node confidence styling and sourced-vs-hypothesis distinction.
2. **API backend** — prompt intake, research orchestration, graph synthesis, export generation, policy enforcement. Single service for MVP.
3. **Research service** — search/retrieval, source normalization, source-quality scoring, claim extraction. Emits content tagged as untrusted.
4. **Graph service** — node/edge creation, confidence scoring, path saving, graph versioning, provenance preservation.
5. **Spec export service** — Markdown research brief, feature spec, epic/task export, open-question generation; enforces the Output Contract.
6. **Policy & audit layer** — tool-call contracts (default-deny), prompt-injection checks, export gating, append-only audit logs.

### Data model (entities)

`Project` · `PromptSession` · `AnchoredIntent` · `ResearchSource` · `EvidenceCard` ·
`Graph` · `GraphNode` · `GraphEdge` · `SavedPath` · `ExportArtifact` · `PolicyVerdict` ·
`AuditEvent`. (To be detailed in `data-model.md` at Phase 0 closeout.)

### Data stores

- **Primary database (managed Postgres)** — projects, prompt sessions, anchored intents, graphs, nodes, edges, evidence cards, saved paths, exports, policy verdicts.
- **Object storage (with retention/object-lock)** — export files, SBOMs, build attestations, audit-log archives.
- **Vector/search index** — *optional, post-MVP* — source recall, branch comparison, semantic clustering.

### Graph object model (contract)

```json
{
  "graph_id": "uuid",
  "prompt": "raw user prompt",
  "anchored_intent": {
    "summary": "short natural-language intent",
    "keywords": ["k1", "k2"],
    "assumptions": [],
    "ambiguities": []
  },
  "nodes": [
    { "id": "n1", "label": "…", "type": "center|adjacent|unknown|hypothesis|spec_candidate",
      "confidence": 0.0, "status": "sourced|hypothesis|needs_review" }
  ],
  "edges": [
    { "source": "n1", "target": "n2",
      "relationship": "expands|contrasts|depends_on|inspires|risks",
      "rationale": "why this edge exists", "evidence_ids": [], "confidence": 0.0 }
  ],
  "evidence": [
    { "id": "e1", "title": "…", "url": "https://…", "summary": "…",
      "claim_type": "fact|interpretation|analogy|hypothesis" }
  ]
}
```

## Research-to-Spec Pipeline (PAIR)

1. **Prompt intake** — capture raw prompt; detect domain/language/objective; identify missing info and risky ambiguity. *(Untrusted from here on.)*
2. **Intent anchoring** — one-sentence goal; 3–7 keywords; label assumptions/uncertainty; **user approval gate** (Q3).
3. **Research retrieval** — search trusted/user-selected sources within rate+domain limits; fetch summaries + metadata; keep retrieved text isolated as untrusted content.
4. **Possibility expansion** — generate candidates from researched material; classify obvious/adjacent/surprising/contrarian/speculative; require source support or hypothesis label.
5. **Graph synthesis** — build center, rings, edges; attach rationale + confidence to every edge; detect gaps and conflicting evidence.
6. **User steering** — expand/prune/save/compare/regenerate/deepen while preserving provenance.
7. **Spec export** — convert selected paths into research brief / feature spec / epic / experiment plan / reading list.

### Output contract (every export)

Original prompt · anchored intent · selected graph path · evidence summary · open
questions · risks & unknowns · recommended next step · Spec Kit-compatible structure when
exporting to development artifacts · source URLs + confidence labels.

## Security & Supply-Chain Architecture (Articles VI–XI)

### Runtime (least privilege)
- Dedicated service account per permission domain (research, graph, export, audit); **no default compute service accounts**.
- Admin path isolated from the user-facing app path.
- Tool broker mediates all external calls with an explicit per-tool contract; missing contract → deny; external writes → human approval.

### Untrusted-input handling
- Source-boundary tags on every text span: `user | system | research | model | tool`.
- Retrieved content spotlighted/quoted as data; an injection classifier screens research content before it reaches the planner; instruction-like retrieved text is neutralized.
- Private workspace context never injected into research queries unless the user opts in (Article XI).

### Supply chain (CI/CD)
- **Base images**: distroless or Wolfi/Chainguard, **pinned by digest**.
- **SBOM**: generated per build with Syft / CycloneDX, stored in object storage.
- **Scanning**: dependency + image vuln scan; critical findings block deploy.
- **Signing**: cosign signs images and artifacts.
- **Provenance**: SLSA-aligned attestation per build; verified at admission/deploy.
- **CI deploy gate — BLOCK if**: image unsigned · SBOM missing · unresolved critical vuln · base image not approved · provenance attestation missing.

### Audit & forensics
- Append-only / WORM-capable sink records: user action, tool-call intent, agent-contract decision, data-source references, export action, policy verdict.
- No raw secrets/credentials or unnecessary PII in logs.

## Key Decisions & Tradeoffs

- **Pipeline over single mega-prompt** — separating intake/anchoring/retrieval/expansion/synthesis makes each constitution article independently testable and lets us swap models per stage. Cost: orchestration + latency; mitigated by streaming the anchor first, then edges as they ground (latency honesty for SC-001).
- **Untrusted-by-default content tagging** — adds engineering overhead but is the core defense for Article VII and the "no unsourced facts" non-goal.
- **Monolith-first** — one API service for MVP; split into the logical services only after the loop stabilizes (Article V). Risk: refactor later; accepted to reduce early complexity.
- **Confidence as a blended score** (pending clarify Q7) — needed to make SC-003 testable; breakdown surfaced on hover.
- **Managed container platform** (clarify Q5 default) — satisfies least-privilege identity and signed-image admission without standing up Kubernetes admission controllers early.

## Risks & Mitigations

- **Generic edges** → embedding-distinctness gate + non-generic rubric (SC-002).
- **Prompt injection via research** → injection classifier + source-boundary tags + data-not-instruction rendering.
- **Unsourced claims leaking as fact** → claim classifier + hard label/downgrade; audited to SC-005.
- **Latency** → stream intermediate results; cap rings/nodes (clarify Q11).
- **Supply-chain regression** → CI gates are blocking, not advisory (Article IX).

## Phasing (maps to source delivery plan)

- **Phase 0 — Setup & Constitution**: repo baseline, threat model, supply-chain policy. *(this artifact set)*
- **Phase 1 — MVP research→graph loop (P1, US1–US3)**: prompt → intent → keyword center → first+second ring → evidence cards → Markdown brief export.
- **Phase 2 — Spec export & review gates (P2, US4)**: saved branches, compare, feature-spec/epic export, human approval checkpoint, clarifying-question generation.
- **Phase 3 — Research quality & safety hardening**: injection detection, source scoring, claim classification, contradiction detection, audit logging, human-review states.
- **Phase 4 — Persistence, projects, collaboration**: workspaces, saved graphs, version history, branch notes, export history, optional review comments.
- **Phase 5 — Production readiness**: least-privilege deploy, hardened images, SBOM, cosign, SLSA, CI gates, WORM audit storage.

## Artifacts produced alongside this plan

- [tasks.md](./tasks.md) — phased, requirement-mapped task breakdown.
- [analyze.md](./analyze.md) — cross-artifact consistency analysis.
- [backlog.md](./backlog.md) — implementation-ready backlog.
- [data-model.md](./data-model.md) — 12 entities, enums, validation→article map. ✅
- [../../security/threat-model.md](../../security/threat-model.md) — STRIDE + agentic threat classes. ✅
- [../../security/supply-chain-policy.md](../../security/supply-chain-policy.md) — release-gating CI policy. ✅
- *Remaining Phase-0 closeout*: `contracts/` (orchestrator + engine interfaces).
