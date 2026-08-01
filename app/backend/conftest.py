import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

# A developer's local .env (AUTH_DISABLED=1, live API keys) must not change what the
# tests assert — otherwise the auth tests silently pass against a disabled auth layer.
for _var in ("AUTH_DISABLED", "RESEARCH_PROVIDER", "TAVILY_API_KEY",
             "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "DATABASE_URL"):
    os.environ.pop(_var, None)
os.environ["RADICALGRAPH_SKIP_DOTENV"] = "1"
# search_backends/synthesis document these guards as "set by conftest"; make that true, so
# a test that forgets to inject a fake transport fails loudly instead of hitting the network
# (and spending real API credits). run_tests.py repeats this — it never loads conftest.
os.environ.setdefault("RADICALGRAPH_NO_NETWORK", "1")
os.environ.setdefault("RESEARCH_CACHE_DISABLED", "1")
