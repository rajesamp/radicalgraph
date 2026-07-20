# RadicalGraph — Cloud Run deployment

Hosts the **full app** (FastAPI backend + served UI) on a managed container platform with a
public URL. This is the real product, not the static demo. Aligns with the constitution's
supply-chain policy (Art. IX): distroless image, SBOM, cosign signing, SLSA provenance,
least-privilege runtime identity.

## Can Claude run this for me?

**Partly.** Claude generated every file here and can **debug the deploy loop with you**, but
it **cannot execute `gcloud` against your project** — its sandbox has no access to your
`gcloud` auth or your GCP account, and it's blocked from typing into your desktop terminal.
So the flow is: **you run a command → paste the error (or show the terminal) → Claude gives
the fix → repeat** until the URL is live. You stay in control of anything that touches your
cloud identity or spends money; Claude drives the diagnosis.

## Two ways to deploy

### A. Manual one-command (fastest to first deploy)
```bash
gcloud auth login                       # you do this once, on your machine
gcloud config set project YOUR_PROJECT_ID
PROJECT_ID=YOUR_PROJECT_ID REGION=us-central1 bash deploy/deploy.sh
```
`deploy.sh` enables APIs, creates the Artifact Registry repo + least-privilege runtime SA,
builds via Cloud Build (`deploy/cloudbuild.yaml`), deploys, and prints the public URL.

> Build context is the **repo root** (the Dockerfile lives in `deploy/`). Run the commands
> from the repo root so `app/backend` and `app/frontend` are in context.

### B. GitHub Actions on every push (the hardened, gated path)
`.github/workflows/deploy-cloudrun.yml` runs tests → builds → **SBOM (Syft)** → **vuln scan
(Grype, blocks on Critical)** → push → **cosign sign** → **SLSA provenance** → verify →
deploy the **digest-pinned** image. Any failed gate blocks the deploy (Art. IX).

**One-time WIF setup** (no long-lived keys) — run on your machine:
```bash
PROJECT_ID=YOUR_PROJECT_ID
POOL=github-pool; PROVIDER=github-provider
DEPLOY_SA=radicalgraph-ci@$PROJECT_ID.iam.gserviceaccount.com

gcloud iam service-accounts create radicalgraph-ci --project $PROJECT_ID
gcloud iam workload-identity-pools create $POOL --location=global --project $PROJECT_ID
gcloud iam workload-identity-pools providers create-oidc $PROVIDER \
  --location=global --workload-identity-pool=$POOL \
  --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping=google.subject=assertion.sub,attribute.repository=assertion.repository \
  --project $PROJECT_ID
# allow your repo to impersonate the CI SA
gcloud iam service-accounts add-iam-policy-binding $DEPLOY_SA \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')/locations/global/workloadIdentityPools/$POOL/attribute.repository/rajesamp/radicalgraph"
# grant the CI SA deploy permissions (tighten to least privilege as needed)
for R in run.admin artifactregistry.writer iam.serviceAccountUser cloudbuild.builds.editor; do
  gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$DEPLOY_SA" --role="roles/$R"; done
```
Then in the repo: **Settings → Secrets and variables → Actions → Variables**, add:
`GCP_PROJECT_ID`, `GCP_REGION` (e.g. `us-central1`),
`GCP_WIF_PROVIDER` = `projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/github-pool/providers/github-provider`,
`GCP_DEPLOY_SA` = `radicalgraph-ci@PROJECT_ID.iam.gserviceaccount.com`.

## Before you ship (Art. IX checklist)
- [ ] **Pin base images by digest** in `deploy/Dockerfile` (replace the two `TODO` lines):
      `crane digest python:3.12-slim-bookworm` and `crane digest gcr.io/distroless/python3-debian12:nonroot`.
- [ ] Confirm the runtime SA `radicalgraph-run@…` has **only** what it needs (no broad roles).
- [ ] CI gates green (SBOM present, no Critical vulns, image signed, provenance attached).
- [ ] (Later) WORM audit backing + egress deny for metadata endpoints per `security/supply-chain-policy.md`.

## Local sanity check (no cloud)
```bash
cd app/backend && pip install -r requirements.txt && python3 -m radicalgraph
# open http://localhost:8080
```

## Files
- `Dockerfile` — two-stage, distroless runtime, nonroot, `python -m radicalgraph` (reads `$PORT`).
- `service.yaml` — Knative manifest (least-priv SA, scale-to-zero).
- `deploy.sh` — manual one-command deploy.
- `cloudbuild.yaml` — Cloud Build build+push+deploy.
- `../.github/workflows/deploy-cloudrun.yml` — gated CI/CD release pipeline.
- `../.dockerignore` — keeps specs/tests/site out of the image.

## What gets exposed
Public, unauthenticated HTTP at the Cloud Run URL — the three-panel UI + API. The offline
research provider ships by default (no keys). To enable live research later, add a server-side
search key via Cloud Run env/Secret Manager and swap in `LiveResearchProvider` — never expose
keys to the browser (Art. XI/XII).


## Local dev with OrbStack (Docker Compose)

Run the full app locally without any cloud account:

```
orb start
docker compose up --build
open http://localhost:8080
```

Notes:
- Uses `deploy/Dockerfile` (distroless, nonroot) - the same image as Cloud Run.
- Research runs offline via `OfflineResearchProvider` by default; no keys needed.
- Sessions are in-memory and reset on container restart.
- To stop: `docker compose down`.
