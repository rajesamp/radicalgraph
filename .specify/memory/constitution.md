# RadicalGraph Constitution

**Tagline**: *Explore the radicals*

**Former working name**: GenAIdea (retired — see `branding/name-collision-review.md`)

**Version**: 1.1.0 | **Ratified**: 2026-06-27 | **Last Amended**: 2026-06-28

<!--
  This constitution captures the non-negotiable principles for RadicalGraph before
  any spec-driven iteration. Every spec, plan, and task MUST be checkable against
  these articles. Where a feature conflicts with an article, it is revised or carries
  a documented, time-boxed exception. Source of truth derived from
  docs/spec-kit/initial-constitution-and-technical-plan.md (Draft v0.1).
-->

## Mission

RadicalGraph helps serious builders convert vague curiosity into structured,
research-grounded exploration. A user enters a raw prompt, thesis, question, or product
hunch and receives: a distilled anchoring intent, a small set of precise keywords, a
graph of *researched* adjacent and underexplored possibilities, evidence-backed
summaries for each branch, and a path from selected branches into a formal product,
research, or engineering specification.

RadicalGraph is **not** a generic mind-map tool. It is a research-to-spec system that
makes unknown possibilities visible, testable, and actionable.

## Product Principles

### I. Intent Before Expansion (NON-NEGOTIABLE)

The system MUST first infer what the user is trying to discover, build, challenge, or
decide. The graph MUST NOT expand from shallow keyword matching alone. The center node
MUST represent the user's *anchored intent*, not merely the original prompt text. Intent
is summarized in one sentence and 3–7 precise keywords, with assumptions and ambiguity
made explicit.

### II. Research Before Claims (NON-NEGOTIABLE)

Every graph edge MUST be grounded in research, carry a cited source, or be explicitly
marked as a hypothesis. The product MUST distinguish fact, interpretation, analogy,
speculation, and recommendation. Unsupported claims MUST be blocked, downgraded, or
labeled as hypotheses — never presented as established research. This article directly
enforces the non-goal "do not generate unsourced research as facts."

### III. Graph as Reasoning Surface

The graph is not decorative. Each node and edge MUST expose *why* the path exists, what
evidence supports it, and why it may be worth pursuing. The graph MUST support
expansion, pruning, comparison, saving, and export, and MUST visually distinguish
sourced facts from hypotheses.

### IV. Spec-Driven Output

RadicalGraph MUST turn selected graph paths into reusable artifacts: research brief,
feature specification, product epic, experiment plan, reading list, implementation
backlog. **No implementation workflow begins without an approved specification.** This
applies to the product's own outputs and to RadicalGraph's own development.

### V. Simplicity First

The MVP optimizes for one high-quality research → graph → spec loop. Avoid generalized
workflow builders, arbitrary plugin systems, and over-flexible abstractions until the
core loop is validated. Split components only after the MVP loop is stable.

## Security Constitution

RadicalGraph processes untrusted user prompts, web content, model output, and
potentially connected-tool data. **Default posture: fail-closed on ambiguity, least
privilege everywhere, explicit contracts for tool execution.**

### VI. Least Privilege

Each service MUST run under a dedicated service account; no service may use default
cloud compute service accounts. Runtime permissions MUST be scoped to the minimum
resources required. Research, graph generation, export, and audit logging MUST be
separable permission domains. Admin operations MUST be isolated from the user-facing
application path.

### VII. Untrusted Input Handling

User prompts, retrieved web pages/snippets/PDFs/code blocks/RAG content, and
model-generated summaries are all untrusted until validated. Any text attempting to
override system, developer, tool, or policy instructions MUST be treated as prompt
injection. Retrieved content MUST be spotlighted/quoted as **data, never executed as
instruction.** The application MUST preserve source boundaries between: user input,
system instructions, research content, model reasoning artifacts, and tool outputs.

### VIII. Tool-Calling Contract (Default-Deny)

All tool calls MUST be governed by an explicit agent contract. Missing contract means
default-deny. Out-of-contract calls MUST require human review or be blocked. External
writes, posts, messages, purchases, deletions, and repository changes require explicit
user approval. Research retrieval tools may be allowed by default *only* within strict
rate, domain, and data-handling limits.

### IX. Supply-Chain Security

Container images MUST use hardened bases (distroless or Wolfi/Chainguard), pinned by
digest, not floating tags. CI MUST generate an SBOM (Syft / CycloneDX or equivalent),
scan dependencies and images for critical vulnerabilities, sign artifacts and images
with cosign, and generate SLSA-aligned provenance attestations. Deployment MUST verify
signatures, SBOM presence, and provenance before release. **CI MUST block deploy if:**
image is unsigned, SBOM is missing, a critical vulnerability is unresolved, the base
image is not approved, or a provenance attestation is missing.

### X. Audit and Forensics

Security-relevant actions MUST be written to append-only / WORM-capable logs, capturing:
user action, tool-call intent, agent-contract decision, data-source references, export
action, and policy verdict. Logs MUST avoid storing raw secrets, credentials, or
unnecessary personal data. **Each entry MUST be tamper-evident via per-entry hash
chaining** (e.g., `HMAC(prev_hash || entry)`) so deletion or edit of any single entry is
detectable, and high-risk actions SHOULD be individually signed. Sessions SHOULD be
replayable: the model-visible context and tool decisions are reconstructable from the log.

### XI. Privacy and Data Boundaries

Do not train models on user prompts or private research artifacts unless the user
explicitly opts in. Allow users to delete saved projects and exports. Separate public
web research from private user-workspace data. Do not leak private workspace context
into research queries unless the user explicitly includes it.

## Agentic Security Constitution

Added in v1.1.0 from the model-council security review (Claude Sonnet 4.6, GPT-5.5,
Gemini 3.1 Pro). The council's structural conclusion: a guard that inspects a tool call
**after** the model has chosen it is downstream of the real attack surface. Prevention
must move upstream (provenance/dataflow), downward (kernel/egress), and into the supply
chain (signed, pinned artifacts). These articles encode that.

### XII. Agents Rule of Two (NON-NEGOTIABLE)

No single agent session/workflow may combine all three of: (a) exposure to **untrusted
input** (researched web/RAG content, user prompts), (b) access to **secrets or cloud
identity**, and (c) **state-changing or external-communication tools** (egress, writes,
posting). At most two of the three may co-exist in one context; the third must be removed,
brokered behind explicit human approval, or isolated into a separate session. RadicalGraph
ingests untrusted research by design (a), so sessions doing research MUST NOT also hold
deployment secrets or unbounded egress.

### XIII. Enforcement Below the Guard

The tool-contract guard (Art. VIII) is one layer, not the boundary. Because deterministic
string/parser denial is bypassable (encoding tricks, indirect expansion, TOCTOU on
symlinks, alternate binaries), enforcement MUST also exist below it: least-privilege OS
sandboxing (kernel-level filesystem/syscall controls where available), an **egress
default-deny firewall** that blocks cloud-metadata endpoints (`169.254.169.254`,
`[fd00:ec2::254]`, `metadata.google.internal`), the Kubernetes API, and cloud STS except
explicit allowlisted services, and **ephemeral, no-secret runners** for any dependency
install or untrusted-content processing. Path checks MUST canonicalize (resolve symlinks)
at the moment of use to defeat TOCTOU.

### XIV. MCP / Tool Metadata as Supply Chain

Any connected tool or MCP server is a supply-chain object, not a static allowlist entry,
because its **tool descriptions and schemas are model-visible influence channels**.
Approved servers MUST be pinned by container/binary digest **and** by a hash of each tool's
schema and description; any description/schema delta re-triggers human review (defends
rug-pull and tool-poisoning). Tool descriptions MUST be shown in full to the reviewer,
cross-server tool references are disallowed, and dataflow from high-confidentiality tools
into lower-trust tools is restricted. Full description snapshots are logged to WORM
(Art. X). Default-deny on `mcp__*` (Art. VIII) remains the baseline.

## Governance

This constitution supersedes ad-hoc product decisions. Every feature spec MUST include a
"Constitution Check" demonstrating alignment with Articles I–XI before moving to
planning; any deviation requires a documented, time-boxed exception in the plan's
Complexity/Tradeoffs section. Amendments require a version bump (MAJOR: principle
removal/redefinition; MINOR: new principle; PATCH: clarification) and an entry in the
log. Security Articles (VI–XI) are release-gating: a build that violates Article IX
cannot ship regardless of product pressure.

**Amendment Log**
- 1.1.0 (2026-06-28): MINOR — added Articles XII (Agents Rule of Two), XIII (Enforcement Below the Guard), XIV (MCP/Tool Metadata as Supply Chain); strengthened Art. X with HMAC hash-chaining and replay. Source: model-council security review (Claude Sonnet 4.6, GPT-5.5, Gemini 3.1 Pro). See `security/threat-model.md` and `security/supply-chain-policy.md`.
- 1.0.0 (2026-06-27): Initial ratification. Formalized from RadicalGraph Initial Constitution & Technical Plan (Draft v0.1); project renamed from GenAIdea.
