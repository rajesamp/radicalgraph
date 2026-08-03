# RadicalGraph — Cloud Run image (constitution Art. IX: distroless; NOT pinned by digest)
#
# Two-stage build: deps compiled in a slim builder, runtime is Google distroless (no shell,
# no package manager → removes most pipe-to-shell / interpreter-bypass vectors, Art. XIII).
#
# Both base images below are still FLOATING TAGS, and nothing enforces pinning today.
# `.github/workflows/` is empty; the workflow that was drafted to gate a deploy was archived
# unrun to deploy/archived-workflows/deploy-cloudrun.yml, so no CI job runs against this repo
# at all. Pinning is therefore a manual step someone must perform before shipping (Art. IX):
# resolve each tag and replace it with a @sha256:... digest, e.g.
#   crane digest python:3.12-slim-bookworm
#   crane digest gcr.io/distroless/python3-debian12:nonroot

# ---- builder ----
FROM python:3.12-slim-bookworm AS builder
# TODO: pin -> FROM python:3.12-slim-bookworm@sha256:<digest> AS builder
WORKDIR /build
COPY app/backend/requirements.txt .
# install runtime deps into a relocatable prefix; lifecycle scripts are irrelevant for wheels
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---- runtime (distroless, nonroot) ----
FROM gcr.io/distroless/python3-debian12:nonroot
# TODO: pin -> FROM gcr.io/distroless/python3-debian12:nonroot@sha256:<digest>
WORKDIR /app
# python deps
COPY --from=builder /install /usr/local
# application code + the served frontend
COPY app/backend/radicalgraph /app/radicalgraph
COPY app/frontend /app/frontend
ENV PYTHONPATH=/usr/local/lib/python3.12/site-packages \
    PYTHONUNBUFFERED=1 \
    FRONTEND_DIR=/app/frontend \
    PORT=8080 \
    HOST=0.0.0.0
# HOST=0.0.0.0 is REQUIRED: Cloud Run's ingress reaches the container over its own network
# namespace, so a 127.0.0.1 bind fails the startup probe and the revision never serves.
# __main__ defaults to 127.0.0.1, so without this line the image does not serve at all.
# It is safe here only because this image never sets AUTH_DISABLED (see below) and the
# __main__ guard exits 2 on a non-loopback bind whenever the auth bypass is active — the
# guard is what makes it safe, not the address.
# DATABASE_URL, FIREBASE_PROJECT_ID (via ADC — no key file baked into the image, Art. VI),
# and CORS_ORIGINS are supplied at deploy time (see deploy/service.yaml), not baked in here.
# AUTH_DISABLED must NEVER be set in this image / any deployed env — it bypasses Firebase
# token verification and exists only for local `uvicorn --reload` dev.
EXPOSE 8080
USER nonroot
# exec-form; no shell. __main__ reads $PORT.
ENTRYPOINT ["python", "-m", "radicalgraph"]
