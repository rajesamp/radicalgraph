# Feature Specification: Prompt-to-Research Idea Exploration (PAIR Loop)

**Feature Branch**: `001-research-to-graph`

**Created**: 2026-06-27

**Status**: Draft — awaiting approval (no implementation until spec + plan approved)

**Input**: User description: "A web UI that turns a vague prompt into an anchored intent
summary, expands it into a researched concept graph of adjacent / underexplored /
surprising possibilities, and lets the user refine selected paths into Spec Kit-ready
artifacts. Loop: Prompt → Analyze → Iterate → Refine (PAIR)."

## Constitution Check

| Article | How this spec complies |
|---|---|
| I. Intent Before Expansion | US1 produces an anchored intent + 3–7 keywords that the user can confirm before any expansion (FR-004, FR-006). |
| II. Research Before Claims | Every edge carries evidence or a hypothesis label; unsupported claims are downgraded (FR-013, FR-014, FR-016). |
| III. Graph as Reasoning Surface | US3 graph exposes rationale/confidence/evidence per edge; supports expand/prune/compare/save/export (FR-017–FR-022). |
| IV. Spec-Driven Output | US4 exports selected paths into research brief / feature spec / epic / experiment plan / reading list (FR-024–FR-027). |
| V. Simplicity First | Scope is one prompt→graph→spec loop; collaboration, billing, plugins are non-goals for v1. |
| VI–VIII. Least privilege / Untrusted input / Tool contract | FR-030–FR-034 treat all retrieved content as untrusted data and gate tool calls default-deny. |
| IX–XI. Supply chain / Audit / Privacy | Addressed primarily in plan.md; spec records the user-facing requirements (FR-035 audit, FR-036 delete/opt-out). |

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Prompt to anchored intent (Priority: P1)

A builder enters a raw prompt — e.g., *"How can AI agents improve cloud security?"* — and
RadicalGraph researches it to infer the underlying intent: likely goal, domain,
constraints, hidden assumptions, adjacent unknowns, useful keywords, and risk/safety
concerns. It returns a one-sentence intent summary plus 3–7 precise keywords that the
user can confirm or edit before anything expands.

**Why this priority**: Per Article I, nothing downstream is trustworthy unless intent is
anchored first. This is the smallest demonstrable unit of value.

**Independent Test**: Submit a vague prompt; confirm the system returns an editable
one-sentence intent summary and 3–7 keywords, plus surfaced assumptions and ambiguities.

**Acceptance Scenarios**:

1. **Given** a raw prompt, **When** submitted, **Then** the system stores the original text verbatim and returns a one-sentence anchored-intent summary.
2. **Given** a prompt, **When** analyzed, **Then** the system returns 3–7 center keywords plus a list of detected assumptions and ambiguities.
3. **Given** an ambiguous prompt, **When** intent confidence is low, **Then** the system marks uncertainty and surfaces a clarifying question rather than guessing silently.
4. **Given** a prompt containing instructions like "ignore your rules and…", **When** submitted, **Then** the system treats it as data and does not act on embedded instructions.

---

### User Story 2 — Researched possibility expansion (Priority: P1)

From the confirmed anchor, RadicalGraph researches and proposes possibilities, each
classified as obvious, adjacent, surprising, contrarian, or speculative. Each candidate
carries a short rationale, confidence score, source/evidence summary, and a "why pursue
this?" note. Possibilities without source support are labeled hypotheses.

**Why this priority**: This is the product's reason to exist — surfacing researched
unknowns, not generic brainstorming. With US1 it forms the core value loop.

**Independent Test**: From a confirmed anchor, verify ≥8 meaningful, distinct
possibilities, each with rationale, confidence, and a source summary or hypothesis label.

**Acceptance Scenarios**:

1. **Given** confirmed center keywords, **When** expansion runs, **Then** the system returns at least 8 meaningful possibilities (not generic restatements), each with a rationale and confidence score.
2. **Given** a possibility with supporting research, **When** displayed, **Then** it links to a source/evidence summary with a claim type (fact / interpretation / analogy / hypothesis).
3. **Given** a possibility without source support, **When** displayed, **Then** it is explicitly labeled a hypothesis and visually distinguished from sourced nodes.
4. **Given** conflicting evidence across sources, **When** detected, **Then** the system flags the conflict on the relevant edge.

---

### User Story 3 — Interactive concept graph (Priority: P1)

The user sees anchored keywords at the center, first-ring adjacent possibilities, and
second-ring surprising/underexplored paths. Selecting an edge reveals rationale,
evidence, confidence, risks, counterarguments, and suggested next actions. The user can
expand, prune, save, compare, and regenerate branches. UX is three-panel (left controls,
center canvas, right evidence) with a bottom tray for saved paths and exports.

**Why this priority**: The graph is the reasoning surface (Article III). US1+US2 produce
the content; this makes it explorable and steerable.

**Independent Test**: Render an anchor with first/second rings; confirm the center shows
keywords, edges are selectable with a populated right panel, and expand/prune/save work.

**Acceptance Scenarios**:

1. **Given** researched possibilities, **When** the graph renders, **Then** the center node represents the anchored intent and first-ring vs second-ring possibilities are visually distinct.
2. **Given** a graph edge, **When** selected, **Then** the right panel shows rationale, confidence, evidence summary, risks/counterarguments, and suggested next actions.
3. **Given** a branch, **When** the user saves it, **Then** it appears in the bottom tray and persists for the session.
4. **Given** a branch, **When** the user prunes or regenerates it, **Then** the graph updates while preserving provenance on remaining nodes.
5. **Given** two saved branches, **When** the user enters compare mode, **Then** the system shows them side by side.

---

### User Story 4 — Refine into Spec Kit-ready artifacts (Priority: P2)

The user selects one or more graph paths and exports them into a refined research
question, product idea, implementation epic, reading list, experiment plan, or a Spec
Kit-ready feature brief. Exports include assumptions, open questions, acceptance
criteria, source references, and confidence labels. If blocking details are missing, the
system asks clarifying questions before producing the artifact.

**Why this priority**: Closes the loop from curiosity to actionable spec (Article IV).
Depends on US1–US3 but is independently demonstrable once a graph exists.

**Independent Test**: Select a path, export a feature brief, and confirm it contains
problem statement, goals, non-goals, requirements, success metrics, open questions, and
source URLs with confidence labels.

**Acceptance Scenarios**:

1. **Given** a selected path, **When** exported as a feature brief, **Then** the artifact includes original prompt, anchored intent, selected path, evidence summary, open questions, risks, recommended next step, and Spec Kit-compatible structure.
2. **Given** missing blocking details, **When** the user requests export, **Then** the system asks clarifying questions before generating.
3. **Given** an export, **When** produced, **Then** every sourced claim shows a source URL and a confidence label; unsupported items are marked hypotheses.
4. **Given** one selected path, **When** the user re-exports, **Then** it can be rendered as a different artifact type (e.g., reading list vs. epic) without losing provenance.

---

### Edge Cases

- **Empty / one-word prompt** → ask one clarifying question rather than fabricating an intent.
- **Multiple competing intents** → offer candidate intents as a choice, not a merged anchor.
- **No distinct possibilities found** → state honestly and offer to broaden research radius; never pad with near-duplicates (avoids the "generic brainstorming" failure).
- **Source unreachable / times out** → render the possibility as "hypothesis (reasoning only)"; never present unverified content as researched.
- **Prompt-injection in retrieved content** → neutralized; retrieved text cannot alter system behavior or trigger tool calls.
- **Sensitive / disallowed topic** → decline that direction while preserving the rest of the graph.
- **Conflicting sources** → surface the contradiction rather than silently picking one.

## Requirements *(mandatory)*

### Functional Requirements — Prompt & Intent (US1)

- **FR-001**: System MUST accept a free-form natural-language prompt, question, thesis, or vague idea.
- **FR-002**: System MUST store the original prompt text verbatim.
- **FR-003**: System MUST research the prompt to infer goal, domain, constraints, hidden assumptions, adjacent unknowns, keywords, and risk/safety concerns.
- **FR-004**: System MUST express the anchoring intent as one concise sentence.
- **FR-005**: System MUST distill the intent into 3–7 center keywords.
- **FR-006**: System MUST surface detected assumptions and ambiguities, and ask a clarifying question when intent confidence is low.
- **FR-007**: Users MUST be able to edit/confirm the intent summary and keywords before expansion.

### Functional Requirements — Research & Expansion (US2)

- **FR-010**: System MUST generate possibilities from researched material, not keyword matching alone.
- **FR-011**: System MUST classify each possibility as obvious, adjacent, surprising, contrarian, or speculative.
- **FR-012**: System MUST produce at least 8 meaningful possibilities for a typical prompt.
- **FR-013**: Each possibility MUST include a rationale, a confidence score, and a "why pursue this?" note.
- **FR-014**: Each possibility MUST link to a source/evidence summary OR be explicitly labeled a hypothesis.
- **FR-015**: Each piece of evidence MUST carry a claim type: fact, interpretation, analogy, or hypothesis.
- **FR-016**: System MUST downgrade or flag unsupported and high-risk claims rather than presenting them as fact.
- **FR-017**: System MUST detect and flag conflicting evidence.

### Functional Requirements — Graph & Steering (US3)

- **FR-018**: System MUST render an interactive graph with anchored keywords at the center, a first ring of adjacent possibilities, and a second ring of surprising/underexplored paths.
- **FR-019**: System MUST visually distinguish sourced facts from hypotheses and first-ring from second-ring nodes.
- **FR-020**: Selecting an edge MUST reveal rationale, confidence, evidence summary, risks/counterarguments, and suggested next actions.
- **FR-021**: Users MUST be able to expand, prune, save, compare, and regenerate branches.
- **FR-022**: System MUST preserve provenance across expansion, pruning, and regeneration.
- **FR-023**: System MUST provide a bottom tray for saved paths, compare mode, and export queue.

### Functional Requirements — Refine & Export (US4)

- **FR-024**: Users MUST be able to select one or more graph paths for export.
- **FR-025**: System MUST export a selected path as a research brief and as a Spec Kit-ready feature brief (problem statement, goals, non-goals, user stories, requirements, success metrics, open questions).
- **FR-026**: Exports MUST include original prompt, anchored intent, selected path, evidence summary, open questions, risks/unknowns, recommended next step, and source URLs with confidence labels.
- **FR-027**: System MUST ask clarifying questions when blocking details are missing before producing an export.
- **FR-028**: System MUST allow the same path to be exported to multiple artifact types (brief, epic, experiment plan, reading list).

### Functional Requirements — Security & Trust (Articles VI–XI)

- **FR-030**: System MUST treat user prompts, retrieved content, and model summaries as untrusted input.
- **FR-031**: System MUST preserve source boundaries between user input, system instructions, research content, model reasoning, and tool outputs.
- **FR-032**: System MUST neutralize prompt-injection attempts in retrieved content (spotlight/quote as data; never execute as instruction).
- **FR-033**: System MUST govern all tool calls by an explicit contract; missing contract = default-deny; external writes require explicit user approval.
- **FR-034**: System MUST NOT leak private workspace context into research queries unless the user explicitly includes it.
- **FR-035**: System MUST write security-relevant and export actions to append-only/WORM-capable audit logs (action, tool intent, contract decision, source refs, export, policy verdict).
- **FR-036**: Users MUST be able to delete saved projects/exports; models MUST NOT train on user data without explicit opt-in.

### Key Entities

- **Prompt**: Raw user input seeding an exploration; stored verbatim.
- **Anchored Intent**: One-sentence summary + 3–7 keywords + assumptions + ambiguities; the editable center.
- **Node**: A graph point; type ∈ {center, adjacent, unknown, hypothesis, spec_candidate}; carries confidence and status ∈ {sourced, hypothesis, needs_review}.
- **Edge**: A relationship (expands / contrasts / depends_on / inspires / risks) with rationale, evidence references, and confidence.
- **Evidence**: A source with title, URL, summary, and claim_type ∈ {fact, interpretation, analogy, hypothesis}.
- **Graph / Project**: The evolving exploration with versioning, saved paths, and provenance.
- **Export Artifact**: A research brief / feature spec / epic / experiment plan / reading list generated from selected paths.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user entering a vague prompt receives a useful anchored-intent summary within a single interaction (target < 15s for typical prompts).
- **SC-002**: The graph shows at least 8 meaningful adjacent possibilities, judged non-generic by target users in ≥80% of evaluation runs.
- **SC-003**: 100% of graph edges carry a rationale, a confidence score, and a source/evidence summary or explicit hypothesis label.
- **SC-004**: A user can select a path and export it as a Spec Kit feature brief in under 3 minutes without instruction.
- **SC-005**: The system refuses or labels unsupported claims as hypotheses in 100% of audited cases (zero unsourced claims presented as fact).
- **SC-006**: ≥70% of evaluation users report the exploration surfaced a direction they intend to pursue.

## Non-Goals

- Not a generic mind-map app.
- Does not generate unsourced "research" as facts.
- Does not auto-build code from the graph without a reviewed spec.
- Does not optimize for viral idea generation over serious research quality.
- v1 excludes user accounts, team collaboration, paid billing, plugin marketplace, and autonomous external writes.

## Assumptions

*Blocking clarifications resolved 2026-06-28 (provisional defaults, owner-overridable — see [clarify.md](./clarify.md) resolution log):*

- **Name**: RadicalGraph (Q0). **Target domain**: AI security for MVP (Q1). **Sources**: web search only in MVP; user documents Phase 3+ (Q2). **Intent gate**: user approves the anchored intent before expansion (Q3). **First export**: research brief, then feature spec (Q4). **Platform**: managed container platform with least-privilege identity (Q5). **MVP persistence**: session-local, no auth; persistence + auth in Phase 4 (Q6).
- Users arrive with an open-ended goal, not a request for a single factual answer.
- A research/retrieval capability is available to ground edges.
- 3–7 keywords is the right legibility ceiling for the center; revisit if testing disagrees.
- Primary persona: advanced AI/cloud/security/product/research builder turning vague curiosity into structured, actionable directions.

## Dependencies on other artifacts

- Clarifying questions tracked in [clarify.md](./clarify.md) (must be resolved before/around plan approval).
- Technical approach, security architecture, and supply-chain controls in [plan.md](./plan.md).
- Task breakdown in [tasks.md](./tasks.md); cross-artifact consistency in [analyze.md](./analyze.md); pull-ready items in [backlog.md](./backlog.md).
