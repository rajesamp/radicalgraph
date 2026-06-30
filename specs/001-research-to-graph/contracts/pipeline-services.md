# Pipeline-Service Contracts — Internal Engine Interfaces

Transport-agnostic interfaces for the PAIR pipeline (plan.md §Architecture). Each is
independently testable. Inputs/outputs reference [../data-model.md](../data-model.md).
Notation is illustrative (TypeScript-style signatures) — **interface design, not
implementation**.

## Orchestrator (owns sequencing + state)

```
expandSession(sessionId) → Graph            // runs stages 2–5, enforces Art. I gate
pursue(graphId, nodeId)  → Graph            // re-anchor + sub-expansion, preserves provenance
```
Responsibilities: ordering, history/versioning, provenance preservation (FR-022), emitting
AuditEvents (Art. X), and ensuring research runs in a no-secret context (Art. XII).

---

## 1. IntentEngine  (stage: Analyze)
```
infer(prompt: string, ctx: {domain?}) → {
  summary: string,
  keywords: string[],          // MUST be length 3..7  (FR-005)
  assumptions: string[],
  ambiguities: string[],
  confidence: number,          // [0,1]
  clarifyingQuestion?: string  // set when confidence < threshold (FR-006)
}
```
- Input `prompt` is `user_untrusted`; engine MUST NOT act on embedded instructions (Art. VII).
- Postcondition: `3 ≤ keywords.length ≤ 7`. Never fabricates an intent for empty/one-word
  prompts — returns a `clarifyingQuestion` instead (edge cases in spec).

## 2. ResearchProvenanceService  (stage: Research retrieval)
```
retrieve(query: string, policy: RetrievalPolicy) → ResearchSource[]
extractEvidence(source: ResearchSource, claim: string) → EvidenceCard
```
- ALL retrieval goes through the tool-broker (see [tool-broker.md](./tool-broker.md)); calls
  outside policy are denied (Art. VIII). `RetrievalPolicy` carries rate/domain/allow-list
  limits (clarify Q9).
- Returns content tagged `research_untrusted`; runs an injection/Unicode-concealment scan and
  sets `injection_flag`; flagged content is excluded from any instruction context (FR-032,
  Art. VII, threat-model T1).
- `EvidenceCard.claim_type ∈ {fact,interpretation,analogy,hypothesis}` (FR-015).

## 3. PossibilityEngine  (stage: Possibility expansion)
```
generate(intent: AnchoredIntent, evidence: EvidenceCard[]) → Candidate[]
// Candidate = { label, ring:1|2, novelty_class, rationale, why_pursue, evidenceIds[] }
```
- Biased toward non-obvious, cross-domain directions (FR-010). Produces ≥ enough candidates
  to yield ≥8 distinct survivors after scoring (FR-012/SC-002).
- Each Candidate MUST carry `rationale` + `why_pursue` (FR-013) and either `evidenceIds` or
  be marked hypothesis (FR-014).

## 4. DistinctnessNoveltyScorer  (stage: scoring/dedupe)
```
score(candidates: Candidate[], intent: AnchoredIntent) → ScoredCandidate[]
// adds: confidence:number, noveltyScore:number; drops near-duplicates
```
- Embedding-distinctness gate removes near-duplicates so each survivor is meaningfully
  distinct (FR-011); novelty class maps to ring (FR-016/FR-018). Metric per clarify Q8;
  confidence semantics per Q7 (numeric + categorical band, Q13).

## 5. GraphSynthesizer  (stage: Graph synthesis)
```
synthesize(intent, scored: ScoredCandidate[]) → Graph
```
- Builds exactly one `center` node + first/second rings + edges; attaches rationale +
  confidence to every edge (FR-013); sets `conflict_flag` on contradicting evidence (FR-017).
- Hard invariant (Art. II): no edge persists without rationale + confidence + (evidence OR
  hypothesis-typed target). Violations fail synthesis, not silently drop the requirement.

## 6. ExportService  (stage: Refine)
```
export(pathIds: uuid[], type: ArtifactType, format) → ExportArtifact
clarify(pathIds): string[]    // blocking questions, if any (FR-027)
```
- Emits the required `output_contract` keys (FR-026). Implementation-ready types require
  prior user approval (Art. IV). Preserves source URLs + confidence labels on every claim.

## Error & observability contract (all services)
- Throw typed errors mapping to the API error envelope; set `retryable` honestly.
- Source-unreachable/timeout ⇒ degrade a possibility to `hypothesis (reasoning only)`, never
  present as researched (spec edge cases, SC-005).
- Every stage transition emits an AuditEvent (actor, intent, source refs, verdict) under the
  HMAC chain (Art. X).
