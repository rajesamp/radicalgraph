# Archived workflows

Workflows here are **not** wired into CI. GitHub only runs workflows under
`.github/workflows/`; moving a file here disables it.

## `deploy-cloudrun.yml`

Archived in Phase 0 (ST-0.H.2). It was drafted to gate a Cloud Run deploy on SBOM
generation, a Grype scan, cosign signing, SLSA provenance and verify-before-deploy —
but it never completed a green run, and the repo has never produced a signature, an
SBOM, or an attestation. Leaving it in `.github/workflows/` implied a supply-chain
gate that does not exist.

The hosted deploy path is deferred. The file is kept verbatim as the starting point
for whoever picks it up: it still needs a real GCP project, Workload Identity
Federation, an Artifact Registry repo, and the two base-image digest pins that are
still `TODO` in `deploy/Dockerfile`.

See `deploy/README.md` for current status and `security/supply-chain-policy.md` for
the target policy (target — not enforced).
