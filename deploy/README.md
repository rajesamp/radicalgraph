# RadicalGraph — Cloud Run deployment

> ## Status: DEFERRED — nothing here has ever been deployed
>
> The hosted Cloud Run path is **not** the current direction (see `HANDOVER.md`). The gated
> CI workflow this document describes never completed a green run and has been archived,
> unrun, to `deploy/archived-workflows/deploy-cloudrun.yml` — it is no longer under
> `.github/workflows/`, so it does not execute. No image from this repo has ever been
> signed, SBOM'd, or attested, and `deploy/Dockerfile`'s base images are still floating
> tags with `TODO` digest pins. Everything below is a **target**, kept for whoever picks
> the path back up — not a description of what runs today.

Hosts the **full app** (FastAPI backend + served UI) on a managed container platform with a
public URL. This is the real product, not the static demo. The intent is to meet the
constitution's supply-chain policy (Art. IX) — distroless image, SBOM, cosign signing, SLSA
provenance, least-privilege runtime identity — **none of which is implemented or enforced
today**; see `security/supply-chain-policy.md` for that target policy.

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

### B. GitHub Actions on every push (the hardened, gated path — TARGET, not implemented)
**This pipeline does not exist.** The draft at `deploy/archived-workflows/deploy-cloudrun.yml`
was *intended* to run tests → build → **SBOM (Syft)** → **vuln scan (Grype, blocking on
Critical)** → push → **cosign sign** → **SLSA provenance** → verify → deploy the
**digest-pinned** image, with any failed gate blocking the deploy (Art. IX). It never ran
green and it is no longer under `.github/workflows/`, so none of those gates run. Reviving
it means restoring the file to `.github/workflows/`, doing the WIF setup below, pinning the
base-image digests, and then proving each gate actually fires.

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

## One-time setup for auth + persistence (new — do this before first deploy)

The app now requires Google Sign-In and a real Postgres database (previously: no login, in-memory
only, wiped on every restart — see the auth/DB gap discussion). None of this can run from here;
it needs your authenticated `gcloud` — run it yourself or via Claude Code CLI on your machine.

1. **Cloud SQL Postgres instance**
   ```bash
   gcloud sql instances create radicalgraph-db --database-version=POSTGRES_16 \
     --tier=db-f1-micro --region=$REGION --project=$PROJECT_ID
   gcloud sql databases create radicalgraph --instance=radicalgraph-db --project=$PROJECT_ID
   gcloud sql users create radicalgraph --instance=radicalgraph-db --password=CHOOSE_A_PASSWORD --project=$PROJECT_ID
   ```
2. **Store the connection string in Secret Manager** (referenced by `service.yaml`'s `DATABASE_URL`):
   ```bash
   echo -n "postgresql+psycopg2://radicalgraph:CHOOSE_A_PASSWORD@/radicalgraph?host=/cloudsql/$PROJECT_ID:$REGION:radicalgraph-db" \
     | gcloud secrets create radicalgraph-database-url --data-file=- --project=$PROJECT_ID
   gcloud secrets add-iam-policy-binding radicalgraph-database-url \
     --member="serviceAccount:radicalgraph-run@$PROJECT_ID.iam.gserviceaccount.com" \
     --role=roles/secretmanager.secretAccessor --project=$PROJECT_ID
   ```
3. **Enable Firebase Authentication** (Google provider) on the project — via the
   [Firebase console](https://console.firebase.google.com), attach it to `$PROJECT_ID`, enable
   the **Google** sign-in provider under Authentication → Sign-in method.
4. **Grant the runtime SA permission to verify tokens**: `roles/firebaseauth.admin` (or the
   narrower custom role covering `identitytoolkit.*` verify calls) on `radicalgraph-run@…`.
5. **Fill in `app/frontend/index.html`'s `FIREBASE_CONFIG`** with the web app config from
   Firebase console → Project settings → General → Your apps → SDK setup (apiKey, authDomain,
   projectId). This is public/client-side config, not a secret.
6. Update `service.yaml`'s `run.googleapis.com/cloudsql-instances` and `FIREBASE_PROJECT_ID`
   placeholders to your real `PROJECT_ID`/`REGION`.
7. Local dev without any of this set up: run with `AUTH_DISABLED=1` (skips token verification,
   fixed dev user) and no `DATABASE_URL` (falls back to pure in-memory) — **never set
   `AUTH_DISABLED` in the deployed service**.

## Local sanity check (no cloud)
```bash
cd app/backend && pip install -r requirements.txt && python3 -m radicalgraph
# open http://localhost:8080
```

## Files
- `Dockerfile` — two-stage, distroless runtime, nonroot, `python -m radicalgraph` (reads `$PORT`).
  Base images are **not** digest-pinned yet — two `TODO` lines mark where the digests go.
- `service.yaml` — Knative manifest (least-priv SA, scale-to-zero).
- `deploy.sh` — manual one-command deploy.
- `cloudbuild.yaml` — Cloud Build build+push+deploy.
- `archived-workflows/deploy-cloudrun.yml` — the drafted gated CI/CD release pipeline,
  archived and inert (it is not under `.github/workflows/`, so GitHub never runs it).
- `../.dockerignore` — keeps specs/tests/site out of the image.

## What gets exposed
Public, unauthenticated HTTP at the Cloud Run URL — the three-panel UI + API. The offline
research provider ships by default (no keys). To enable live research later, add a server-side
search key via Cloud Run env/Secret Manager and swap in `LiveResearchProvider` — never expose
keys to the browser (Art. XI/XII).
