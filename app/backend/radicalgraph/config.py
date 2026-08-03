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
        _warn_env_file_ignored()
        return
    load_dotenv(_ENV_FILE, override=False)


def _warn_env_file_ignored() -> None:
    """A .env exists but nothing can read it. Staying silent here cost real debugging time:
    the app ran the templated offline lenses while .env said RESEARCH_PROVIDER=live, and
    status()'s env_file_found=True read as "config loaded" because the file really was
    there. Only warn when the file asks for something we are now dropping, so a zero-install
    run of the pure-Python core stays quiet."""
    try:
        text = _ENV_FILE.read_text()
    except OSError:
        return
    asks_for_live = any(
        line.strip().lower().startswith("research_provider=live")
        for line in text.splitlines())
    if not asks_for_live:
        return
    print(f"warning: {_ENV_FILE} sets RESEARCH_PROVIDER=live but python-dotenv is not "
          f"installed for {sys.executable}, so the file is being IGNORED. Live research "
          f"and LLM synthesis are OFF and directions will come from the templated offline "
          f"lenses. Fix: python3 -m pip install python-dotenv (or run app/backend/run.sh, "
          f"which pins its own .venv).", file=sys.stderr)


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
