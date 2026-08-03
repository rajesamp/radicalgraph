# RadicalGraph — *Explore the radicals*

![RadicalGraph launch teaser](teaser.gif)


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
│   ├── supply-chain-policy.md            ← TARGET policy (SLSA L3, cosign, MCP pinning, WORM) — gates nothing today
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
| `implement` | tasks.md Phases 1–4 | ✅ **implemented** (`app/` backend + frontend) |
| `implement` | tasks.md Phase 5 | ❌ **not delivered** (supply-chain gates unbuilt — see below) |
| `validate` | tasks.md Phase 6 | 🟡 automated SCs pass (`tests/test_validation.py`); SC-004/SC-006 user studies pending |

**Web UI name**: **RadicalGraph** (decided; GenAIdea retired — see `branding/name-collision-review.md`).

## Status: Phases 0–4 implemented; Phase 5 (supply chain) not delivered

Per-task map in `specs/001-research-to-graph/tasks.md`:

1. ✅ **Phases 0–4**: PAIR loop backend (`app/backend/radicalgraph/`), three-panel frontend
   (`app/frontend/`), exports, safety hardening, persistence — **52/52 tests pass**
   (`python3 app/backend/run_tests.py`, zero-dependency runner).
2. ❌ **Phase 5 (supply chain)**: **not delivered.** What exists is the written policy
   (`security/supply-chain-policy.md`, status: draft) and a `deploy/` directory that has
   never been deployed. Specifically: the CI workflow was drafted, never completed a green
   run, and is now archived unrun at `deploy/archived-workflows/deploy-cloudrun.yml`, so no
   SBOM/Grype/cosign/SLSA/verify-before-deploy gate runs anywhere; `deploy/Dockerfile` uses
   a distroless runtime but its base images are **not** digest-pinned (two literal `TODO`
   lines); the least-privilege runtime service account exists only as a manifest in
   `deploy/service.yaml`; and no artifact from this repo has ever been signed, SBOM'd, or
   attested — there has been no release. The audit sink (`audit.ChainedAuditLog`) is
   append-only and HMAC-chained, **not** WORM: there is no storage-layer object lock, its
   HMAC key is process-ephemeral, and it is not wired to durable storage.
3. 🟡 **Phase 6**: SC-001/002/003/005 validated in `tests/test_validation.py`;
   SC-004 and SC-006 need moderated user studies before GA.

Remaining pre-GA work: user-study validation (T083/T085) and the whole of Phase 5 above —
starting with the Dockerfile digest-pin TODOs against a real registry.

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
