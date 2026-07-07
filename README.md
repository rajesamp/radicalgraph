# RadicalGraph — *Explore the radicals*

![RadicalGraph launch teaser](teaser.gif)

> **Live animation** (full interactivity): [`launch-teaser.html`](https://rajesamp.github.io/radicalgraph/launch-teaser.html) · [reusable template](https://rajesamp.github.io/radicalgraph/teaser-template.html)

*(formerly working-named GenAIdea — see `branding/name-collision-review.md`)*

A GitHub [Spec Kit](https://github.com/github/spec-kit) scaffold for **RadicalGraph**: a
web product that turns a vague prompt into an **anchored intent**, expands it into a
**researched concept graph** of adjacent / surprising / underexplored possibilities, and
refines selected paths into **Spec Kit-ready artifacts**. The engine is the **PAIR loop** —
**P**rompt → **A**nalyze → **I**terate → **R**efine.

> **Spec-driven discipline**: per the constitution (Article IV), no implementation code
> is written until the spec and plan are approved. This repo currently contains
> specification artifacts only.

## Structure

```
RadicalGraph/
├── README.md
├── teaser.gif                                ← animated GIF (embedded above, plays on GitHub)
├── launch-teaser.html                        ← pixel-art launch animation (RadicalGraph)
├── teaser-template.html                      ← reusable reskinnable teaser template
├── branding/
│   └── name-collision-review.md          ← why GenAIdea was retired; screen of RadicalGraph + backups
├── .specify/
│   └── memory/
│       └── constitution.md               ← 14 articles incl. agentic-security (v1.1.0)
├── security/
│   ├── threat-model.md                   ← STRIDE + 4 agentic threat classes (council-informed)
│   ├── supply-chain-policy.md            ← release-gating CI policy (SLSA L3, cosign, MCP pinning, WORM)
│   └── god-mode-conformance.md           ← SENTINEL 5-Principles / M0–M4 conformance audit
└── specs/
    └── 001-research-to-graph/
        ├── spec.md                       ← /specify  — PAIR user stories, FRs, success criteria, non-goals
        ├── clarify.md                    ← /clarify  — blocking + non-blocking questions w/ defaults
        ├── plan.md                       ← /plan     — architecture, pipeline, security/supply-chain
        ├── data-model.md                 ← Phase-0   — 12 entities, enums, validation→article map
        ├── tasks.md                      ← /tasks    — phased, requirement-mapped tasks
        ├── analyze.md                    ← /analyze  — cross-artifact consistency + coverage matrices
        ├── backlog.md                    ← implementation-ready, estimated backlog
        └── contracts/                    ← Phase-0   — API, pipeline-service, tool-broker interfaces
```

## Spec Kit workflow status

| Phase | Artifact | Status |
|---|---|---|
| `constitution` | `.specify/memory/constitution.md` | ✅ drafted |
| `specify` | `spec.md` | ✅ drafted |
| `clarify` | `clarify.md` | ⏳ Q1–Q6 open (defaults recorded) |
| `plan` | `plan.md` | ✅ drafted |
| `tasks` | `tasks.md` | ✅ drafted |
| `analyze` | `analyze.md` | ✅ **APPROVED** (Rev 2) — all blockers closed |
| `implement` | tasks.md Phase 1 | 🟢 cleared to start (begin T010, MVP slice A1→C6) |
| `validate` | tasks.md Phase 6 | ⏳ post-implementation (validates SC-001…006) |

**Web UI name**: **RadicalGraph** (decided; GenAIdea retired — see `branding/name-collision-review.md`).

## Status: APPROVED — cleared for Phase 1

All pre-implementation blockers are closed (see `analyze.md` Rev 2):

1. ✅ Clarify **Q0–Q6** resolved (name, domain, sources, intent-gate, first export, platform, auth).
2. ✅ **SC-002**/**SC-003** metrics accepted (Q7 confidence formula, Q8 distinctness gate) — all 6 success criteria testable.
3. ✅ Security **God Mode/SENTINEL conformance** pass complete (P1–P5 satisfied).

The `/analyze` verdict is **APPROVED → ready for `/implement`**: every functional requirement
maps to a task, all 14 constitution articles have downstream coverage, contracts and
data-model enforce the constitution-critical invariants, and no open inconsistencies remain.
Next concrete step: **task T010** (prompt intake), MVP slice A1→A2→A4→B1→B2→B3→C1→C2→C3→C6.

**Standing external dependency (not a code blocker):** `.dr` research — DR-01 trademark
clearance required before *public launch*, not before Phase 1.

## Driving this with the real Spec Kit CLI

```bash
specify init radicalgraph
# then, in your agent:
/constitution   /specify   /clarify   /plan   /tasks   /analyze   /implement
```

The Markdown here drops into either the canonical `.specify/` + `specs/` layout (used
above) or the `docs/spec-kit/` path noted in the source plan.
