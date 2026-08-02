"""Loads .env into os.environ, then exposes the research-provider settings.

Import this before anything that reads os.environ. python-dotenv is optional: the
pure-Python core and run_tests.py must keep running with zero installs, so a missing
dotenv just means "no .env file support", not an error.
"""
from __future__ import annotations
import os
import sys
from pathlib import Path

_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _warn_if_world_readable() -> None:
    """.env holds live API keys. Default file creation gives 0644, so a fresh copy of
    .env.example is readable by every account on the machine — cheap to get wrong, and
    invisible until it matters. Warn rather than chmod: silently changing permissions on
    a user's file is its own surprise."""
    try:
        mode = _ENV_FILE.stat().st_mode
    except OSError:
        return
    if mode & 0o077:
        print(f"warning: {_ENV_FILE} is readable by other users (mode {mode & 0o777:o}). "
              f"It contains API keys — run: chmod 600 {_ENV_FILE}", file=sys.stderr)


def _load_env_file() -> None:
    if os.environ.get("RADICALGRAPH_SKIP_DOTENV") == "1":
        return
    if not _ENV_FILE.exists():
        return
    _warn_if_world_readable()
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(_ENV_FILE, override=False)


_load_env_file()


def provider_mode() -> str:
    """'live' only when explicitly asked for AND a synthesis key is present."""
    mode = os.environ.get("RESEARCH_PROVIDER", "offline").strip().lower()
    if mode == "live" and not (gemini_key() or anthropic_key()):
        return "offline"
    return mode


def tavily_key() -> str | None:
    return os.environ.get("TAVILY_API_KEY") or None


def gemini_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or None


def anthropic_key() -> str | None:
    return os.environ.get("ANTHROPIC_API_KEY") or None


def synthesis_backend() -> str | None:
    """Which LLM actually gets used. Gemini first: its free tier renews, the Anthropic
    trial credit does not — so an unattended app should burn the renewable one."""
    if gemini_key():
        return "gemini"
    if anthropic_key():
        return "anthropic"
    return None


def status() -> dict:
    """Non-secret view of what's configured — safe to log or expose."""
    available = [n for n, present in (("gemini", gemini_key()),
                                      ("anthropic", anthropic_key())) if present]
    return {
        "requested_mode": os.environ.get("RESEARCH_PROVIDER", "offline"),
        "effective_mode": provider_mode(),
        "env_file_found": _ENV_FILE.exists(),
        "search": "tavily" if tavily_key() else None,
        "synthesis": synthesis_backend(),          # the one in use
        "synthesis_available": available,          # everything configured, so a present
                                                   # key is never silently invisible
    }
