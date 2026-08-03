# RadicalGraph — Claude Design kit

Source method: youtube.com/watch?v=kPN564Kol14, 56:11–74:20.

**Revision 3.** Rev 2 was written against a stale snapshot and carried one destructive
step and one that reversed shipped work. Every claim below was checked against the
working tree at commit `2c8d444` on branch `phase-0-honest`. Where a number appears, it
was measured, not remembered.

This is a **design-system retrofit over a working UI**, not a greenfield build. Kun's
starting condition was an empty repo with a README-as-PRD. This repo has an approved
spec, a 14-article constitution, a Python backend, a 399-line single-file frontend, and
222 passing tests. Three steps of his method invert as a result.

---

## Step 0 — Push the repo

**Rev 2 said to copy `scratchpad/rg` into `~/Documents/radicalgraph` and `git init`. Do
not do that.** The premise was wrong: it searched `~/Documents`, found nothing, and
concluded the project existed only under the session scratchpad.

The repo is at **`~/Downloads/radicalgraph`** — a real git repo, remote
`rajesamp/radicalgraph`, branch `phase-0-honest`, five commits.

`scratchpad/rg` also exists, but it is a throwaway copy a verification agent made for
mutation testing. `git log` there returns `fatal: not a git repository`, and its
`app/frontend/index.html` differs from the real one — it predates the live-research fix,
the edge-click handler, the label fixes and `PHASE0-HANDOFF.md`. Copying it would produce
a third divergent tree, from the stale one, with no history, orphaning the real repo.

What is actually needed for Step 2 is a reachable URL:

```bash
cd ~/Downloads/radicalgraph && git push -u origin phase-0-honest
```

---

## Step 1 — PRD: already written, and stronger than his

Do **not** rewrite the spec into a Kun-style README. Point Claude Design at what exists,
in priority order:

1. `specs/001-research-to-graph/spec.md` — user stories, FRs, success criteria, Non-Goals
2. `README.md` — one-paragraph product framing (the PAIR loop)
3. `app/frontend/index.html` — the existing three-panel UI, 399 lines, single file
4. `PHASE0-HANDOFF.md` — **read this before designing anything on the graph panel.** It
   records which visual encodings were deliberately removed and why.

---

## Step 2 — Claude Design setup

- **Design systems → New design system**
- **Company name** → `RadicalGraph`
- **Repo URL** → the pushed repo from Step 0
- **Link code → YES.** Inverted from the video. Kun answered no because his repo held one
  README. There is a real frontend and a real spec here; linking lets the system read the
  existing three-panel layout instead of inventing one.

---

## Step 3 — Notes field

His prompt said "figure out the main screens." Yours must not — the screens exist.

```
This repo has a working implementation: a Python backend and a single-file frontend at
app/frontend/index.html (three-panel layout — controls left, concept graph centre,
evidence and rationale right, with a saved-paths/export tray beneath the graph).

Read specs/001-research-to-graph/spec.md for the product requirements. Four user stories:
prompt to anchored intent, researched possibility expansion, interactive concept graph,
and refine-into-artifacts. It has an explicit Non-Goals section — respect it.

I do NOT want new screens invented. I want a design system retrofitted over the existing
UI so future panels and components stay consistent.

Challenge the visual treatment and layout ergonomics freely — use your judgment for the
best experience. Keep the information architecture the spec's user stories describe.

Desktop-first web app. Dense, exploratory, research-oriented: the user steers a concept
graph, compares branches, and reads provenance. Precise and calm, not playful. Density
and scanability matter more than whitespace.

Light and dark mode. Responsive breakpoints for desktop and tablet. Define empty,
loading, streaming and error states — a live research expansion takes ten to twenty
seconds against the web, so loading is a first-class state, not an edge case.

One hard constraint, described in PHASE0-HANDOFF.md: no per-node visual property may
encode how well-evidenced a direction is. Every direction is presented as an unvalidated
hypothesis and they must be visually indistinguishable from one another. See the graph
panel section for what is available to encode instead.
```

"Precise and calm" is a reading of a research-exploration tool, not something the spec
states. Change it if it is wrong.

---

## Step 4 — The graph panel

Kun's app had no data visualization. This one is *named* for one, so the concept graph is
the core surface and a generic design system will not produce a usable one. Load the
**`dataviz`** skill before any graph styling lands.

**Rev 2 asked here for "a categorical palette for node types (adjacent / surprising /
underexplored)". Do not build that.** Those are `novelty_class` values, and they were
deliberately removed. The model emits `novelty_class` and `ring` in the *same JSON object*
as `evidence_ids`, so colouring or sizing nodes by them turned the graph into a visible
map of which directions had no evidence behind them. Node colour is now a single hue and
orbital radius comes from array index. Reintroducing that encoding breaks at least
`test_every_index_html_in_repo_is_stripped_of_fabricated_trust`,
`test_no_index_html_computes_a_drawn_property_from_a_retired_field`,
`test_no_index_html_reads_a_graph_field_the_wire_does_not_send` and
`test_wire_drops_ring_and_novelty_class_for_layout_orbit`.

**A per-node categorical palette is a Phase 1 deliverable**, once a real provenance model
exists to justify the categories.

This is the entire shape the client receives — nothing else is available to encode:

```
graph    id, session_id, version, nodes, edges, evidence, sources,
         parent_graph_id, created_at
node     id, label, type ("center" | "direction"), layout_orbit (1 | 2)
edge     id, source, target, relationship, rationale, why_pursue,
         evidence_ids, conflict_flag
evidence id, source_id, summary, claim_type, supports
source   id, title, url, origin, injection_flag
```

So ask the design system for, as its own component spec rather than a screenshot:

- **Edge treatment** — this is the highest-value surface. Rationale and evidence live on
  the *edge*, not the node, so the connection is what a user aims at. Hover, focus,
  selected and dimmed-sibling states; how a selected path reads against unselected ones.
- **Node captions** — labels run 30–45 characters and wrap to up to four lines inside a
  circle. Typography, wrapping and overflow ergonomics at that density.
- **Layout** — two orbits (`layout_orbit`), 10 directions typical. Collision, label
  crowding, and what happens at 20.
- **Legend, tooltip and empty/loading states** for a long-running expansion.
- **Light/dark parity** for all of the above.

`conflict_flag` and evidence count are the only legitimate per-item signals today, and
both are already disclosed in text. Treat any proposal to promote them to a visual
channel as a change to the honesty invariant, not as styling.

---

## Step 5 — Model choice

Sonnet first. Kun's Opus run fell over; Sonnet produced a usable system. Escalate only if
output reads generic. The spec here is detailed enough to give the model real constraints,
which is what makes the cheaper tier viable.

---

## Step 6 — Iterate on the prototype, not the spec

Click through and give feedback **on the specific element**. His two real examples,
mechanical then directional:

- mechanical: "the text is not even centered"
- directional: "the overall design does not feel like an app for children, at least not
  enough — lean more into fun and friendly"

Hold the directional note until you have seen a real screen, not swatches.

---

## Step 7 — Assets, asked for explicitly

He got nothing usable until he named the output format:

- favicon set (16/32/180/192/512 + `.ico`)
- OG / social card (1200×630)
- logo lockup: full, compact, icon-only; SVG and PNG each
- `teaser.gif` and `teaser-template.html` already exist at the repo root — hand them over
  as existing brand input rather than letting the system invent a competing mark

---

## Step 8 — Export and hand off

Claude Design → **Share → Project archive** → zip to `~/Downloads`. Then:

```
Our design team came back with a design system and mocks.
Archive: ~/Downloads/<file>.zip

Copy the design system into the repo, then retrofit app/frontend/index.html to follow it.

Do not change the information architecture in specs/001-research-to-graph/spec.md.
Do not reintroduce any per-node visual encoding of evidence backing — read
PHASE0-HANDOFF.md first.

Keep all tests passing: cd app/backend && python3 run_tests.py (92 passed, 0 failed)
and cd app/frontend/tests && npm test (130 passed, 0 failed).
```

---

## Load-bearing constraints

**Phase numbering collides. Fix it before anyone else reads these docs.**
`specs/001-research-to-graph/tasks.md` numbers *feature* phases 0–4. `PHASE0-HANDOFF.md`
describes "Phase 0 (Honest & Inert)", a separate and much later honesty epic. Two
different things are called Phase 0. Rename one.

**Constitution Article IV** — the actual text is *"No implementation workflow begins
without an approved specification."* (Rev 2 paraphrased it as "no implementation code
until spec **and plan** are approved," which is not what it says.) A visual retrofit of an
already-approved UI is arguably inside the existing approval, but that is a decision to
make explicitly: does the design system land as a new spec artifact, or as a change under
`001-research-to-graph`? Deciding after the fact is how spec-driven repos rot.

**DR-01 trademark clearance** (README.md:85) is required before public launch. It does not
block design work, but it does block shipping a logo publicly — do not treat the brand
mark as final until DR-01 clears.

**Phase 5 (supply chain) is undelivered.** Base images are unpinned, nothing has been
signed or attested, and the CI workflow is archived unrun. Irrelevant to design, listed so
nobody reads the README's deploy section as a shipping path.

**Two other things a designer will trip over**, both recorded in `PHASE0-HANDOFF.md`:
the anchored-intent centre label is still naive keyword extraction (it can read
"stop / warehouse / robot / fleet / from"), and `run.sh` must be used to start the app —
starting uvicorn by hand can silently fall back to the offline template corpus and make
the graph look broken.
