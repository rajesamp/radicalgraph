"""Zero-dependency test runner + minimal pytest shim.

The suite is written as standard pytest (test_*.py with @pytest.fixture / pytest.raises).
If pytest is installed, just run `pytest`. This runner lets the same files execute with
only the Python standard library (no network/install needed), so verification is portable.
"""
import os, sys, types, inspect, traceback, importlib, contextlib, pathlib

# This runner does NOT load conftest.py, so the isolation conftest provides for pytest has
# to be repeated here or the suite silently runs against the developer's real .env, live
# API keys and a real cache file. Set before any radicalgraph import.
os.environ["RADICALGRAPH_SKIP_DOTENV"] = "1"
os.environ.setdefault("RADICALGRAPH_NO_NETWORK", "1")     # search/synthesis refuse to dial out
os.environ.setdefault("RESEARCH_CACHE_DISABLED", "1")     # no stray cache file in the tree
for _var in ("AUTH_DISABLED", "RESEARCH_PROVIDER", "TAVILY_API_KEY",
             "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "DATABASE_URL"):
    os.environ.pop(_var, None)

# --- minimal pytest shim ---
pytest = types.ModuleType("pytest")
_FIXTURES = {}

def fixture(fn):
    _FIXTURES[fn.__name__] = fn
    fn._is_fixture = True
    return fn

class _ExcInfo:
    def __init__(self):
        self.value = None

@contextlib.contextmanager
def raises(exc):
    info = _ExcInfo()
    try:
        yield info
    except exc as e:
        info.value = e
        return
    except Exception as e:  # wrong exception type
        raise AssertionError(f"expected {exc.__name__}, got {type(e).__name__}")
    raise AssertionError(f"expected {exc.__name__}, nothing raised")

pytest.fixture = fixture
pytest.raises = raises
sys.modules["pytest"] = pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

MODULES = ["tests.test_pair_loop", "tests.test_broker"]
# make tests a package-free import path
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "tests"))
MODULES = ["test_pair_loop", "test_broker", "test_exports", "test_safety", "test_phase4",
           "test_validation", "test_honesty"]

passed = failed = 0
fails = []
for modname in MODULES:
    mod = importlib.import_module(modname)
    for name, fn in sorted(vars(mod).items()):
        if not (name.startswith("test_") and callable(fn)):
            continue
        kwargs = {}
        for pname in inspect.signature(fn).parameters:
            if pname in _FIXTURES:
                kwargs[pname] = _FIXTURES[pname]()
        try:
            fn(**kwargs)
            passed += 1
            print(f"PASS {modname}::{name}")
        except Exception as e:
            failed += 1
            fails.append((modname, name, e))
            print(f"FAIL {modname}::{name}: {e}")

print(f"\n{passed} passed, {failed} failed")
if fails:
    print("\n--- tracebacks ---")
    for m, n, e in fails:
        print(f"\n{m}::{n}")
        traceback.print_exception(type(e), e, e.__traceback__)
sys.exit(1 if failed else 0)
