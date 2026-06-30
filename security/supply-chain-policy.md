# RadicalGraph Supply-Chain & Deployment Policy (Phase 0)

**Date**: 2026-06-28 | **Status**: Draft | **Constitution**: v1.1.0 (Articles IX, XIII, XIV)
**Provenance**: Synthesized from the model-council security review (Claude Sonnet 4.6,
GPT-5.5, Gemini 3.1 Pro, 2026-06-28). The council's mandate: supply-chain hardening must be
**policy-enforced at admission, not advisory**.

This policy is **release-gating** (Art. IX): a build that violates a MUST cannot ship.

## 1. Build provenance & signing

| Control | Requirement |
|---|---|
| Build platform | Hosted, dedicated builders; builds isolated from each other (no cross-build influence); signing keys unreachable to build steps → **SLSA Build L3**. |
| Provenance | Generate SLSA v1.0 provenance attestation per artifact; verify at deploy/admission. |
| Signing | Sign images **and** release artifacts with **cosign** (keyless OIDC: `--certificate-identity`, `--certificate-oidc-issuer`). |
| SBOM | Generate per build with **Syft** (or CycloneDX); store in object storage alongside the image; scan with Grype/Trivy. |

## 2. Base images & runtime

- Base images MUST be **distroless or Wolfi/Chainguard**, **pinned by digest** (never floating tags).
- Prefer **shell-less** runtime images (no `/bin/sh`, no package manager) for agent/research
  runners — removes most pipe-to-shell and interpreter-bypass vectors (Art. XIII).
- One responsibility per image; research/retrieval, graph, export, audit run as separate
  least-privilege workloads (Art. VI).

## 3. Admission gating (the enforcement point)

Deploy only if an admission controller verifies signature + provenance + SBOM:

- **Sigstore policy-controller** or **Kyverno `verifyImages`** gates agent runners on cosign
  signatures, SLSA L3 provenance, and SBOM presence; resolves tags→digests; **rejects images
  with no matching policy by default.**
- **CI/CD MUST block deploy if** (Art. IX): image unsigned · digest unpinned · SBOM missing ·
  unresolved critical vuln · base image not on the approved list · provenance attestation
  missing.

## 4. Dependency intake (install-time is the dominant attack vector)

- Disable lifecycle scripts by default: `npm install --ignore-scripts`; pnpm/yarn
  equivalents; **no `node-gyp`/`binding.gyp` execution** from upstream; **no `.pth`
  auto-exec** in shared Python.
- Require lockfiles + digest pinning; install **only** in disposable, **no-secret** builders
  with **egress denied except to approved registries** (Art. XII/XIII).
- Route all packages through an **internal mirror with malware/quarantine gates**; terminate
  builds that attempt install-time execution.
- Treat `npx`/`uvx`/`bunx`/`pnpm dlx`/`curl | sh` inside an agent session with secrets or
  repo write as **M4 — deny**.

## 5. MCP / tool-connector governance (Art. XIV)

Any connected MCP server or tool is a pinned supply-chain object:

- Pin server **container/binary digest** + **tool-schema hash** + **tool-description hash**.
- **Re-trigger human review on any description/schema delta** (rug-pull / tool-poisoning defense).
- Show full model-visible tool descriptions to the reviewer; disallow cross-server tool
  references; restrict dataflow from high-confidentiality tools into lower-trust tools.
- Snapshot full descriptions to WORM (Art. X). Default-deny `mcp__*` until contracted (Art. VIII).
- Audit auth-helper config paths (`apiKeyHelper`, `awsAuthRefresh`, `awsCredentialExport`,
  `gcpAuthRefresh`) — never interpolate untrusted values into `shell=true` (CVE-2026-35022).

## 6. Egress & cloud-identity isolation (Art. XIII)

- **Egress default-deny firewall**; allowlist per destination, each evaluated as a potential
  covert channel.
- **Block** cloud-metadata + control-plane from agent/research sandboxes: `169.254.169.254`,
  `[fd00:ec2::254]`, `metadata.google.internal`, kube-apiserver, cloud STS, RFC1918 except
  allowlisted services.
- IMDSv2 `HttpTokens=required` + low hop limit; no instance role on research/build hosts
  unless required; K8s `automountServiceAccountToken: false` for agent pods (bounded
  projected tokens only when needed).

## 7. Audit integrity (Art. X)

- Append-only / **WORM** storage: S3 Object Lock (Compliance), GCS Bucket Lock, or equivalent;
  retention per clarify Q10 (default 1 yr).
- **Per-entry HMAC hash chaining** (`HMAC(prev_hash || entry)`) so single-entry deletion/edit
  is detectable; sign high-risk entries.
- Log: prompt intake, research query, source refs, tool-call intent, contract decision, graph
  gen, edge rationale, export action, policy verdict, **and MCP description snapshots**.
- No raw secrets/credentials/unneeded PII in logs.

## 8. Operating-environment hardening (if RadicalGraph is built/run via an agentic harness)

The council found concrete defects in a published Claude Code hardening kit that apply to any
harness used to *develop* RadicalGraph:

- Pin the harness to advisory-minimum versions (the council lists ≥ 2.1.84 for the worktree
  trust bypass; 7 of 10 reviewed CVEs fire **before** a PreToolUse guard exists — version
  pinning is not optional).
- `disableBypassPermissionsMode: true` (boolean — the kit's `"disable"` string is a type bug
  that fails open); set `disableAllHooks: false` and define guard hooks in **managed** settings
  (else `allowManagedHooksOnly: true` silently disables them); move `git worktree add` to
  **deny**.
- Add prompt-layer scanning (`UserPromptSubmit`) and compound-chain detection
  (`PostToolBatch`) — guards on the tool call alone miss injection vectors and multi-tool
  exfil chains.
- Verify hook/script integrity at session start (signature, not just a recorded SHA256);
  open with `O_NOFOLLOW`; canonicalize paths at use.

## 8b. SENTINEL classifier hardening (God Mode conformance)

The tool-broker classifier is itself a hardened artifact (see
[god-mode-conformance.md](./god-mode-conformance.md)):
- **Sign the verdict schema** with cosign; verify at admission alongside images.
- **SLSA L3 provenance** covers the classifier weights **and** the guardrail prompt artifact.
- Classifier runs with **zero egress** and a **pinned, signed model digest**.
- The **HUMAN_IN_LOOP `/reviews` endpoint is a separate service** with separate auth and no
  tool access (blast-radius isolation).
- Verdicts → WORM + HMAC chain (Art. X); malformed verdict ⇒ upstream treats as BLOCK.

## 9. Incident response (operational, ongoing)

- **Detection triggers** per severity: M3/M4 audit events, parse failures, config-change
  attempts, egress to a denied destination, MCP description delta.
- **Containment**: kill session; snapshot WORM log; isolate runner.
- **Key-rotation SLA**: 90-day default; **24-hour mandatory** after suspected compromise —
  rotate model/API keys, GitHub/npm/PyPI tokens, cloud SA, Vault, K8s SA, SSH.
- **Forensics**: HMAC-chained audit log + session recording (asciinema-style) + deterministic
  replay of model-visible context and tool decisions.
- **Recovery**: re-run the full verification matrix before resuming; re-scan on every
  harness/MCP/OS/dependency upgrade.

## 10. CI gate checklist (copy into pipeline)

```
[ ] base image is approved + digest-pinned (no floating tags)
[ ] SBOM generated (Syft/CycloneDX) and stored
[ ] no unresolved CRITICAL vulns (Grype/Trivy)
[ ] image + artifacts cosign-signed (keyless OIDC)
[ ] SLSA L3 provenance attached and verifies
[ ] admission policy (policy-controller/Kyverno) passes
[ ] dependency install ran with --ignore-scripts in no-secret builder
[ ] egress deny verified (metadata/STS/K8s unreachable from runner)
[ ] MCP servers pinned (digest + schema-hash + description-hash); no deltas unreviewed
[ ] audit WORM + HMAC-chain self-test passes
=> ANY unchecked box BLOCKS deploy
```

## Sources (from the council review)
- SLSA v1.0 levels (L2/L3); Sigstore policy-controller; Kyverno verifyImages; Sigstore cosign keyless.
- Chainguard — Miasma Phantom Gyp (2026); Semgrep — chalk/debug/color (2025-09); Hacktron — `openai-mcp` typosquat.
- Invariant Labs — MCP tool poisoning; JFrog CVE-2025-6514; GHSA-479q-mw77-pmr5 / CVE-2026-35022.
- Microsoft — Agents Rule of Two / Claude Code GHA case (2026-06); Mitiga — Skillgate instruction-file corpus (2026).
- Claude Sonnet 4.6 council notes — advisory minimum-version table, managed-settings config defects.
