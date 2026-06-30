# RadicalGraph — Cloud Run image (constitution Art. IX: distroless, pinned by digest)
#
# Two-stage build: deps compiled in a slim builder, runtime is Google distroless (no shell,
# no package manager → removes most pipe-to-shell / interpreter-bypass vectors, Art. XIII).
#
# PIN BY DIGEST before shipping (Art. IX). The tags below are placeholders — replace each
# with a @sha256:... digest you resolve in your registry, e.g.:
#   crane digest python:3.12-slim-bookworm
#   crane digest gcr.io/distroless/python3-debian12:nonroot
# CI fails the build if a floating tag is used (see .github/workflows/deploy-cloudrun.yml).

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
    PORT=8080
EXPOSE 8080
USER nonroot
# exec-form; no shell. __main__ reads $PORT.
ENTRYPOINT ["python", "-m", "radicalgraph"]
