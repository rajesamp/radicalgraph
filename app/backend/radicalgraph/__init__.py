"""RadicalGraph backend — Phase 1 MVP (PAIR loop + SENTINEL security spine).

Spec-driven: implements specs/001-research-to-graph (constitution v1.1.0).
Pure-Python core (engines, broker, orchestrator) with a thin FastAPI adapter.
Session-local store, offline providers (no network/keys required).
"""
__version__ = "0.1.0"
