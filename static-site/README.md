# RadicalGraph — static demo (GitHub Pages)

A **self-contained, in-browser** version of RadicalGraph — no backend, no API keys, no
network. The whole PAIR loop (Prompt → Analyze → approve intent → graph of adjacent/radical
possibilities → pursue/undo → export) runs client-side in `index.html`. Research grounding
uses a small **seeded AI-security corpus**, so some directions show as **sourced** and the
rest as honestly-labeled **hypothesis** — the same distinction the full app enforces.

> This is the public showcase. The real product (live research, SENTINEL tool-broker,
> HMAC-chained audit, approval gates) needs a backend — deploy that to Cloud Run (see
> `../deploy/`). GitHub Pages can only serve static files, so it hosts this demo, not the API.

## Publish to GitHub Pages (user `rajesamp`)

**Option A — project site** → served at `https://rajesamp.github.io/radicalgraph/`
1. Create a repo, e.g. `radicalgraph`, under your account.
2. Copy the contents of this `static-site/` folder to the repo root (so `index.html` and
   `.nojekyll` are at the top level).
   ```bash
   git init && git add . && git commit -m "RadicalGraph static demo"
   git branch -M main
   git remote add origin https://github.com/rajesamp/radicalgraph.git
   git push -u origin main
   ```
3. Repo → **Settings → Pages** → "Build and deployment" → Source: **Deploy from a branch**,
   Branch: **main**, folder: **/ (root)** → Save.
4. Wait ~1 min → live at `https://rajesamp.github.io/radicalgraph/`.

**Option B — user site** → served at `https://rajesamp.github.io/`
Name the repo exactly `rajesamp.github.io`, push these files to its root, and Pages is on by
default.

**Option C — keep it in the monorepo** → if `index.html` lives under `/static-site` (or
`/docs`) of an existing repo, set Pages Source folder to `/docs` (rename the folder to `docs`)
or use the Actions workflow below.

### Optional: auto-deploy with GitHub Actions
If you'd rather not flip the Pages setting, add `.github/workflows/pages.yml`:
```yaml
name: Deploy static demo to Pages
on: { push: { branches: [main] } }
permissions: { pages: write, id-token: write }
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: { name: github-pages, url: "${{ steps.deploy.outputs.page_url }}" }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/upload-pages-artifact@v3
        with: { path: ./static-site }   # or ./ if files are at root
      - id: deploy
        uses: actions/deploy-pages@v4
```

## Files
- `index.html` — the entire demo (HTML + CSS + JS in one file).
- `.nojekyll` — tells Pages to serve files as-is (skip Jekyll processing).

The `.nojekyll` file is intentionally empty.
