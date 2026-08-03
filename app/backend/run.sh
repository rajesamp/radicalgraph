#!/usr/bin/env bash
# Run the RadicalGraph MVP locally.
#
# This script pins the interpreter to ./.venv on purpose. It used to `pip install` with
# whatever `python3` resolved to and then `exec uvicorn`, which resolved to a DIFFERENT
# interpreter on the PATH. The result was silent and expensive: that interpreter had no
# python-dotenv, config.py treats a missing dotenv as "no .env support" and returns
# quietly, so RESEARCH_PROVIDER=live never reached os.environ and every graph fell back to
# the ten templated heuristic lenses in engines._LENSES. The app looked like it was
# working and was running the demo scaffold instead of live research.
set -euo pipefail
cd "$(dirname "$0")"

VENV=".venv"
if [ ! -x "$VENV/bin/python" ]; then
  echo "creating $VENV ..."
  python3 -m venv "$VENV"
fi

"$VENV/bin/python" -m pip install --quiet --upgrade pip
"$VENV/bin/python" -m pip install --quiet -r requirements.txt

# Report the provider BEFORE serving, so "why am I seeing template directions" is answered
# at startup instead of by reading graph output. effective_mode=offline here means either
# no key or no dotenv — config.status() distinguishes them.
"$VENV/bin/python" - <<'PY'
from radicalgraph import config
s = config.status()
print(f"research provider: requested={s['requested_mode']} effective={s['effective_mode']} "
      f"search={s['search']} synthesis={s['synthesis']}")
if s["effective_mode"] != "live":
    print("  -> directions will come from the templated offline lenses, not live research.")
PY

exec "$VENV/bin/python" -m uvicorn radicalgraph.api:app --reload --host 127.0.0.1 --port 8000
