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
