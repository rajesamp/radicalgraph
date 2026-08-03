"""Phase 0 ST-0.2.2 — executing guard: the pipeline cannot present fabricated trust.

These tests drive the REAL orchestrator end to end (session -> anchor -> approve ->
expand -> save path -> export) for every ArtifactType. They exist because a rendered
number or a High/Medium/Low band is read by users as an earned trust signal; nothing
in the pipeline earns one yet.

Round 2 (tests 8-14) widens the blast radius to the defect classes an adversarial pass
found still open after Round 1: checks scoped to one file while a second demo page went
unchecked, status leaking through prose while the marker said "hypothesis", seeded
fixture URLs rendered as citations, and security headers absent on the 500 path. Those
tests reach outside the pipeline — they read every index.html in the repo and drive the
HTTP app — so this module is no longer purely a pipeline suite.

The Wire round (tests 20-25) moves off rendered markdown entirely and onto the JSON: the
clarification's independence from NodeStatus, and the `status`/`confidence` strip on every
graph that crosses the HTTP boundary. Nothing guarded either, so the API body shipped
`"status": "sourced"` for a node the UI simultaneously labelled a hypothesis.

The Close round (tests 26-29) exists because the Wire round's HTTP tests never issued a
request. api.py could not be imported on the documented runner (`python3` = 3.9: a PEP 604
`str | None` inside a pydantic model raised at class creation), so tests 13, 21 and 25 each
caught the ImportError, printed an UNVERIFIED-BEHAVIOURALLY line and degraded to a
source-level string check — while still reporting PASS. Four rounds asserted "the wire is
clean" from grep. api.py now uses Optional[...] and imports on 3.9, so those fallbacks are
GONE from this file: if the HTTP layer ever stops being exercisable these tests go red
rather than green-with-a-print. On top of that the Close round guards the three leaks the
key-level checks structurally could not see — `node.type` as a perfect status oracle,
`confidence`/`quality_score`/`trust_tag` riding out on `evidence[]` and `sources[]`, and
seeded fixture URLs crossing the graph wire raw.

The Live round (tests 30-33) closes the structural gap that let five rounds each fix one
leak and ship the next. Every test above it drives the OFFLINE fixture path, because
conftest.py and run_tests.py delete RESEARCH_PROVIDER and both API keys — correct for
hermeticity, and the reason `ring`/`novelty_class` were kept: on the fixture path they
really are static `_LENSES` constants fixed before any evidence lookup. The app ships
RESEARCH_PROVIDER=live, and there synthesis.SCHEMA makes the MODEL emit `ring`,
`novelty_class` AND `evidence_ids` in one object per direction, which made the pair
injective into NodeStatus — a full oracle, drawn by the browser as an outer orbit holding
exactly the unsourced directions. These tests build a live-path graph with no network and
no key (only synthesis.urllib_post is replaced) and then ENUMERATE the keys actually
present on the wire instead of checking a list of field names, because a hardcoded list is
how each of the previous leaks got through. The offline equivalents are kept alongside,
not replaced: both modes ship.

The Final round (tests 34-36) applies that same lesson to the two places the Live round did
not reach: the PAGES, and the live-path PROSE.

  - Every page guard in this file was scoped to a hardcoded field list. Test 8 banned
    `band(`, the innerHTML sinks and `.confidence` and had no ring/novelty assertion at all,
    which is why the Live round's fix landed on the repo-root demo with zero coverage and a
    verifier had to find it by hand. Test 34 replaces the list with a DERIVED one: every
    property name models.py carries that api._wire_graph does not send is retired, computed
    at run time from a real graph, and no index.html may read a graph field outside the wire
    key set. A leak reinstated under a name nobody has thought of yet fails that check on
    the same line as `ring` would.
  - Test 35 pins the drawing's source invariant: the radius selector in each page reads
    `layout_orbit` and nothing else, and no expression feeding a drawn attribute reads a
    retired field. What a Python source scan can and cannot say about a rendered picture is
    stated in that test rather than implied.
  - Test 9 (why_pursue prose is one constant) ran OFFLINE only, which is the exact shape of
    every previous escape. Test 36 runs the live path through the same `post_fn` seam with a
    stub that writes DELIBERATELY status-revealing `why_pursue` sentences, and asserts the
    shipped pipeline discards every one of them.
"""
import re
import ast
import sys
import os
import json
import types
import runpy
import difflib
import pathlib
import importlib
import contextlib
import pytest
from radicalgraph import config, engines, persistence, synthesis
from radicalgraph.orchestrator import Orchestrator
from radicalgraph.providers import OfflineResearchProvider
from radicalgraph.models import NodeType, NodeStatus, ArtifactType, to_dict

PROMPT = "How can AI agents improve cloud security with least-privilege identity and audit?"

# A bare decimal in 0.x form. Deliberately anchored to a leading `0.` rather than any
# decimal: version strings (1.2.3), thresholds like "≥1" and evidence counts must not
# trip it, but every confidence value this codebase produces is in 0.0-1.0.
FLOAT_RE = re.compile(r"\b0\.\d+\b")
# Every bracketed status marker the renderers emit: `_[hypothesis]_`, and historically
# `_[sourced, High]_`. Asserting on the marker form (not on the bare words) keeps prose
# like "Sources" or "high-quality" from producing false failures.
MARKER_RE = re.compile(r"_\[([^\]]+)\]_")
BANDS = ("High", "Medium", "Low")
# Types whose renderers put a per-direction bracketed marker on each direction.
MARKED_TYPES = (ArtifactType.RESEARCH_BRIEF, ArtifactType.FEATURE_SPEC,
                ArtifactType.PRODUCT_EPIC, ArtifactType.IMPLEMENTATION_BACKLOG)
APPROVAL_NEEDED = ("feature_spec", "product_epic", "implementation_backlog")


@pytest.fixture
def orc():
    return Orchestrator()


def _full_path(orc):
    """Session with EVERY non-center direction selected — sourced, hypothesis and
    needs-review nodes all land in the same artifact."""
    s = orc.create_session(PROMPT)
    orc.anchor(s.id); orc.approve_intent(s.id, approved=True)
    g = orc.expand(s.id)
    center = [n for n in g.nodes if n.type == NodeType.CENTER][0]
    poss = [n for n in g.nodes if n.type != NodeType.CENTER]
    p = orc.save_path(g.id, [center.id] + [n.id for n in poss])
    return s, g, p, poss


def _all_artifacts(orc):
    s, g, p, poss = _full_path(orc)
    for at in ArtifactType:
        art = orc.export(s.id, p.id, at, approved=at.value in APPROVAL_NEEDED,
                         acknowledge_clarifications=True)
        yield at, art, poss


# 1 — no fabricated confidence float reaches the page
def test_no_confidence_float_in_any_export(orc):
    for at, art, _ in _all_artifacts(orc):
        assert not FLOAT_RE.search(art.content), \
            f"{at.value} renders a confidence float: {FLOAT_RE.findall(art.content)}"


# 2 — no High/Medium/Low trust band, in either marker form the renderers ever used
def test_no_trust_band_in_any_export(orc):
    for at, art, _ in _all_artifacts(orc):
        for band in BANDS:
            assert f"_[{band}]_" not in art.content, f"{at.value} renders band {band}"
            assert f", {band}]_" not in art.content, f"{at.value} renders band {band}"
        assert "## Confidence" not in art.content, f"{at.value} keeps the Confidence section"


# 3 — no `sourced` status marker: the pipeline cannot claim a direction is sourced
def test_no_sourced_status_marker_in_any_export(orc):
    for at, art, _ in _all_artifacts(orc):
        assert not re.search(r"\bsourced\b", art.content, re.I), \
            f"{at.value} presents a sourced status"


# 4 — every direction listed is marked hypothesis, and no marker says anything else
def test_every_direction_is_marked_hypothesis(orc):
    for at, art, poss in _all_artifacts(orc):
        markers = MARKER_RE.findall(art.content)
        assert all(m == "hypothesis" for m in markers), \
            f"{at.value} emits non-hypothesis markers: {sorted(set(markers))}"
        if at in MARKED_TYPES:
            assert len(markers) >= len(poss), \
                f"{at.value} marks {len(markers)} of {len(poss)} directions"
        if at == ArtifactType.EXPERIMENT_PLAN:
            assert art.content.count("**Status of basis:** hypothesis") == len(poss)
        # The evidence-status tail carries a hypothesis label for every direction,
        # including reading_list, which renders no per-direction line.
        for n in poss:
            assert f"{n.label}: hypothesis" in art.content, \
                f"{at.value} omits the hypothesis label for {n.label}"


# 5 — contract key survives (stability) but carries no float and no band
def test_confidence_labels_contract_key_is_stable_and_empty_of_trust(orc):
    for at, art, _ in _all_artifacts(orc):
        labels = art.output_contract["confidence_labels"]
        assert labels, f"{at.value} has an empty confidence_labels contract entry"
        for lbl in labels:
            assert not FLOAT_RE.search(lbl), f"{at.value} label carries a float: {lbl}"
            for band in BANDS:
                assert not re.search(rf"\b{band}\b", lbl), \
                    f"{at.value} label carries band {band}: {lbl}"


# 6 — compare rows lost the fabricated scalar and the provenance claim
def test_compare_rows_carry_no_fabricated_trust(orc):
    s, g, p1, _ = _full_path(orc)
    center = [n for n in g.nodes if n.type == NodeType.CENTER][0]
    other = [n for n in g.nodes if n.type != NodeType.CENTER][0]
    p2 = orc.save_path(g.id, [center.id, other.id])
    rows = orc.compare([p1.id, p2.id])
    assert len(rows) == 2
    for r in rows:
        assert "avg_confidence" not in r and "sourced" not in r
        assert "evidence_count" in r and "hypothesis" in r


# 7 — structural guard: the band function must not come back under a refactor
def test_band_helper_is_gone():
    assert not hasattr(engines, "_band")


# ---------------------------------------------------------------------------
# Round 2. Each test below pins a defect class that the Round 1 suite could not
# see, and that adversarial verification found still open in the shipped code.
# ---------------------------------------------------------------------------

# Resolved from THIS FILE, never hardcoded: app/backend/tests/ -> app/backend/ -> app/ -> repo.
# The Round 1 checks were scoped to app/frontend/ by hand and therefore missed the second
# demo page at the repo root entirely; anything that walks has to walk from a relative anchor.
REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", ".pytest_cache"}


def _repo_index_htmls() -> list[pathlib.Path]:
    assert (REPO_ROOT / "app" / "backend" / "radicalgraph").is_dir(), \
        f"REPO_ROOT resolved wrong: {REPO_ROOT}"
    return sorted(p for p in REPO_ROOT.rglob("index.html")
                  if not _SKIP_DIRS & set(p.relative_to(REPO_ROOT).parts))


# Round 3. The arithmetic patterns in (c) below only ever caught `.confidence` being
# multiplied into a visual quantity. They do NOT catch the property being re-displayed as
# a scalar: `${n.confidence}` inside a template literal, or `x.textContent = n.confidence`,
# both render a fabricated number and both sailed past (c) green. So the identifier is now
# banned outright, in every spelling — `.confidence`, `?.confidence`, `["confidence"]`,
# `confidence:` as an object key, a bare local named `confidence`, and the word in prose.
# That is deliberately broader than the defect: an over-broad ban costs one allowlist entry
# with a written reason, whereas a precise one costs a shipped trust signal nobody caught.
CONFIDENCE_RE = re.compile(r"\bconfidence\b", re.I)
# {repo-relative page: {exact stripped line that is allowed, ...}}. EMPTY, and that is a
# fact about the shipped tree, not a placeholder: `grep -in confidence` returns nothing on
# either index.html. Any future entry must carry a comment saying why that line cannot
# render a trust signal — the exception then has to survive review, not just a regex.
CONFIDENCE_ALLOWLIST = {}

# The Final round. Phase 0 retires these six from the DISPLAY and the EGRESS; models.py keeps
# them for Phase 1. Four are the brief's stated minimum (`ring`, `novelty_class`, `status`,
# `confidence`) and are exactly the four that leaked one at a time across rounds 4-6;
# `quality_score` and `trust_tag` are the same retraction on the corpus collections, already
# banned on the wire by BANNED_ANYWHERE and until now not banned on a page at all.
#
# This tuple is the INSTANCE-level half and it is deliberately kept next to, not instead of,
# the derived half: test_no_index_html_reads_a_graph_field_the_wire_does_not_send recomputes
# the retired set from a real graph (model keys minus wire keys) on every run, so it also
# catches a name that does not appear here. Naming these six as well means the guard survives
# models.py dropping a field — at which point the derived set would silently shrink.
RETIRED_BY_NAME = ("ring", "novelty_class", "status", "confidence",
                   "quality_score", "trust_tag")


def _retired_spellings(name: str) -> tuple:
    """Every way JavaScript can read, write or declare a property called `name`.

    `obj.name` and `obj?.name` share one pattern (the `?` is just another character before
    the dot). Computed access with a non-literal key — `obj[k]` where k === "ring" — is NOT
    matched and cannot be, which is stated as a residual rather than papered over: the
    derived guard in test 34 closes the same class from the other side by bounding the whole
    set of properties a page reads off a node or an edge.
    """
    return (rf"\.\s*{name}\b",                        # obj.name / obj?.name
            rf"\[\s*[\"'`]{name}[\"'`]\s*\]",         # obj["name"] / obj['name']
            rf"(?<![\w$.]){name}\s*:")                # { name: ... } object-literal key


# {repo-relative page: {exact stripped line: written reason}}. Same contract as
# CONFIDENCE_ALLOWLIST: an entry is an exception that has to survive review. Matching is on
# the WHOLE stripped line, so editing an allowed line, or adding a second read on it, trips.
RETIRED_FIELD_ALLOWLIST = {
    "app/frontend/index.html": {
        # `r` is the fetch Response returned by apiRaw(), not a graph node. HTTP status codes
        # are transport, and none of these four reaches the DOM as a node property: 401 signs
        # the user out, the 409s drive "nothing to undo" and the clarification dialog, and
        # the throw carries the code into an error string. NodeStatus never reaches this page.
        'if(r.status===401){setStatus("session expired — please sign in again");signOut();'
        'throw new Error("401 unauthorized");}': "fetch Response.status (HTTP 401)",
        'if(!r.ok){const t=await r.text();throw new Error(r.status+" "+t);}':
            "fetch Response.status (HTTP error code in the thrown message)",
        'async function doUndo(){const r=await apiRaw(`/sessions/${SID}/undo`,'
        '{method:"POST"});if(r.status===409){setStatus("nothing to undo");return;}'
        'refreshGraph(await r.json());setStatus("undone");}':
            "fetch Response.status (HTTP 409 = nothing to undo)",
        'if(r.status===409){': "fetch Response.status (HTTP 409 = clarification required)",
    },
}


# 8 — EVERY index.html in the repo, not just the one somebody remembered to check.
def test_every_index_html_in_repo_is_stripped_of_fabricated_trust():
    pages = _repo_index_htmls()
    rel = {str(p.relative_to(REPO_ROOT)) for p in pages}
    # Both known demos must be in scope. The walk (not this list) is what makes a third
    # page added later get checked too; the list only proves the walk is not finding zero.
    assert {"index.html", "app/frontend/index.html"} <= rel, f"walk missed a known page: {rel}"
    for p in pages:
        src = p.read_text(encoding="utf-8")
        who = p.relative_to(REPO_ROOT)
        # a) the High/Medium/Low band helper, by any call site
        assert not re.search(r"\bband\s*\(", src), f"{who} still calls a band() helper"
        # ...and the band literals it produced, in case it comes back inlined as a ternary
        for b in BANDS:
            assert not re.search(rf"[\"'`]{b}[\"'`]", src), f"{who} carries a {b} band literal"
        # b) innerHTML: the only assignment left may be the empty-string SVG clear
        for m in re.finditer(r"(\w+)\.innerHTML\s*(\+?=)\s*([^;\n]*)", src):
            target, op, rhs = m.group(1), m.group(2), m.group(3).strip()
            assert op == "=", f"{who} appends to .innerHTML on {target}"
            assert rhs in ('""', "''", "``"), f"{who} assigns .innerHTML on {target}: {rhs}"
            assert "svg" in target.lower(), f"{who} clears .innerHTML on a non-SVG node: {target}"
        # same sink, other spellings — a redirect through these would defeat (b)
        for sink in ("outerHTML", "insertAdjacentHTML", "document.write"):
            assert sink not in src, f"{who} uses {sink}"
        # c) arithmetic on a .confidence property — the source of every drawn trust signal
        #    (bar widths, radii, stroke widths). Reading/copying the property is not the
        #    defect; multiplying it into a visual quantity is.
        for pat in (r"\.confidence\s*[-+*/]", r"[-+*/]\s*[A-Za-z_$][\w$.]*\.confidence\b"):
            assert not re.search(pat, src), \
                f"{who} does arithmetic on .confidence: {re.search(pat, src).group(0)!r}"
        # d) the superset of (c): the identifier at all, anywhere, in any spelling. (c) is
        #    kept above rather than folded in because it names the specific defect class;
        #    this one catches the plain-interpolation case (c) structurally cannot see.
        allowed = CONFIDENCE_ALLOWLIST.get(str(who), ())
        hits = [(i, ln.strip()) for i, ln in enumerate(src.splitlines(), 1)
                if CONFIDENCE_RE.search(ln) and ln.strip() not in allowed]
        assert not hits, \
            f"{who} still references a confidence value (no schema here obliges it): {hits}"
        # e) THE OMISSION THIS ROUND WAS CONVENED FOR. Until now this test banned `band(`,
        #    the innerHTML sinks and `.confidence`, and asserted NOTHING about `ring`,
        #    `novelty_class` or `status`. That is precisely why the Live round's ring fix
        #    reached the repo-root demo with no coverage on it and had to be found by hand.
        #    Every retired field is now banned on every page, in every literal spelling, and
        #    the scan runs on the RAW file rather than a comment-stripped copy: a commented
        #    -out read is caught too, which is over- rather than under-inclusive on purpose.
        lines = src.splitlines()
        allowed = RETIRED_FIELD_ALLOWLIST.get(str(who), {})
        for name in RETIRED_BY_NAME:
            for pat in _retired_spellings(name):
                for m in re.finditer(pat, src):
                    ln = src[:m.start()].count("\n") + 1
                    text = lines[ln - 1].strip()
                    assert text in allowed, (
                        f"{who}:{ln} reads or renders the retired field {name!r} as "
                        f"{m.group(0)!r} — Phase 0 removed it from the wire, so a page that "
                        f"reads it is either drawing a stale trust signal or reviving one: "
                        f"{text[:200]}")


def _split_paths(orc):
    """One sourced-backed path and one evidence-free path over the SAME graph, so the only
    difference between the two exports is whether the selected direction has evidence."""
    s = orc.create_session(PROMPT)
    orc.anchor(s.id); orc.approve_intent(s.id, approved=True)
    g = orc.expand(s.id)
    center = [n for n in g.nodes if n.type == NodeType.CENTER][0]
    eids = {e.target: e.evidence_ids for e in g.edges}
    backed = [n for n in g.nodes if n.type != NodeType.CENTER and eids.get(n.id)]
    bare = [n for n in g.nodes if n.type != NodeType.CENTER and not eids.get(n.id)]
    # Without both, this comparison proves nothing at all — fail loudly rather than vacuously.
    assert backed, "no evidence-backed direction in the graph; the comparison would be vacuous"
    assert bare, "no evidence-free direction in the graph; the comparison would be vacuous"
    sp = orc.save_path(g.id, [center.id, backed[0].id])
    hp = orc.save_path(g.id, [center.id, bare[0].id])
    return s, g, (sp, backed[0]), (hp, bare[0])


def _export_pair(orc, s, sp, hp, at):
    kw = dict(approved=at.value in APPROVAL_NEEDED, acknowledge_clarifications=True)
    return (orc.export(s.id, sp.id, at, **kw).content,
            orc.export(s.id, hp.id, at, **kw).content)


def _rendered_why_pursue(doc: str) -> set:
    """Every string a renderer put in a why_pursue slot in this markdown.

    Extracted from test 9 so the live-path equivalent (test 36) reads the SAME sinks rather
    than growing a second scanner that can drift. The three prefixes are the three sinks
    engines.py has: `- **Why pursue:**` (research_brief / feature_spec / product_epic),
    `- **Hypothesis:**` (experiment_plan) and the `- [P<n>] ... — <why_pursue>` tail of
    implementation_backlog.
    """
    seen = set()
    for ln in doc.splitlines():
        t = ln.strip()
        for prefix in ("- **Why pursue:** ", "- **Hypothesis:** "):
            if t.startswith(prefix):
                seen.add(t[len(prefix):])
        if t.startswith("- [P") and " — " in t:
            seen.add(t.split(" — ", 1)[1])
    return seen


# 9 — the exact leak verification found: the marker said "hypothesis" while the prose
#     sentence next to it was still chosen by `if evidence_ids`.
def test_why_pursue_line_is_identical_for_sourced_and_unsourced_paths(orc):
    s, g, (sp, _), (hp, _) = _split_paths(orc)
    seen = set()
    for at in ArtifactType:
        a, b = _export_pair(orc, s, sp, hp, at)
        for doc in (a, b):
            seen |= _rendered_why_pursue(doc)
    assert len(seen) == 1, \
        f"why_pursue prose branches on evidence — distinct renderings: {sorted(seen)}"
    assert seen == {engines.WHY_PURSUE}, f"unexpected why_pursue prose: {sorted(seen)}"


# 10 — broader form of the same class: NO rendered line may differ between the two paths
#      except the lines that legitimately carry evidence content.
def test_no_rendered_prose_discloses_which_path_had_evidence(orc):
    s, g, (sp, sn), (hp, hn) = _split_paths(orc)
    # Lines whose whole purpose is to report evidence. Everything else must match.
    markers = ("_Evidence (", "_Source:_", "_Reasoning-only", "evidence card(s)",
               engines.FIXTURE_SOURCE_TEXT, "No evidence cards yet", "- (none)")
    summaries = [c.summary for c in g.evidence]

    def norm(doc, node):
        lens = node.label.rsplit(" for ", 1)[0]
        out = []
        for ln in doc.splitlines():
            if any(m in ln for m in markers) or any(x and x in ln for x in summaries):
                continue
            # the direction's own name is not a status channel; both paths name theirs
            out.append(ln.replace(node.label, "<D>").replace(lens.lower(), "<d>")
                         .replace(lens, "<d>"))
        return out

    for at in ArtifactType:
        a, b = _export_pair(orc, s, sp, hp, at)
        na, nb = norm(a, sn), norm(b, hn)
        d = [x for x in difflib.unified_diff(na, nb, "sourced", "unsourced", lineterm="", n=0)]
        assert not d, f"{at.value} prose differs by evidence status:\n" + "\n".join(d)


# 11 — a seeded demo URL rendered as a citation is fabricated provenance.
def test_fixture_urls_are_never_rendered_as_citations(orc):
    # Round 3 rewrite of the non-vacuity tripwire ONLY; every assertion above it is intact
    # and one is now stronger. The Round 2 version proved it was not vacuous by requiring
    # some export's output_contract["source_urls"] to still carry a raw fixture URL — true
    # then, because engines.export() substituted only in the markdown. The Residue phase
    # moved the substitution into the contract too, so that tripwire began asserting the
    # presence of the very defect that had just been fixed, and this test went red. The
    # replacement proves non-vacuity one layer upstream, at the graph, which no display or
    # egress fix can quietly satisfy.
    s, g, p, _ = _full_path(orc)
    raw = [src.url for src in g.sources if engines._FIXTURE_HOST in src.url]
    assert raw, ("the expanded graph carried no example.org source at all — every assertion "
                 "below would hold vacuously; check providers.py seeding")
    saw_fixture_label = False
    for at, art, _ in _all_artifacts(orc):
        assert engines._FIXTURE_HOST not in art.content, \
            f"{at.value} renders a {engines._FIXTURE_HOST} URL as a source"
        # The contract body is a second egress: api.py returns output_contract verbatim, so
        # a machine consumer reading source_urls must not be handed a seeded fixture either.
        fixture_urls = [u for u in art.output_contract["source_urls"]
                        if engines._FIXTURE_HOST in u]
        if fixture_urls:
            assert engines.FIXTURE_SOURCE_TEXT in art.content, \
                f"{at.value} drops {fixture_urls} silently instead of labelling it a fixture"
        assert not fixture_urls, \
            f"{at.value} output_contract['source_urls'] leaks raw fixture URLs: {fixture_urls}"
        if engines.FIXTURE_SOURCE_TEXT in art.content:
            saw_fixture_label = True
    assert saw_fixture_label, \
        "no export labelled a fixture — the seeded corpus never reached a rendered artifact"


# 12 — the redaction must not be so greedy that it hides a genuine source. A guard that
#      swallows real citations would pass test 11 while destroying real provenance.
def test_fixture_redaction_does_not_swallow_real_sources():
    for u in ("https://example.org/x", "http://docs.example.org/y"):
        assert engines._render_source(u) == engines.FIXTURE_SOURCE_TEXT, f"{u} not labelled"
    for u in ("https://nist.gov/sp800", "https://notexample.org/x",
              "https://example.org.evil.example.net/x", "https://example.com/x"):
        assert engines._render_source(u) == u, f"{u} was wrongly redacted"


# 13 — the four security headers, on the success path AND on an unhandled exception.
#      The 500 unwinds PAST the @app.middleware("http") layer (Starlette builds
#      ServerErrorMiddleware outside user middleware), so the middleware alone does not
#      cover it; only the registered Exception handler does.
def test_security_headers_on_200_and_on_unhandled_exception():
    HEADERS = ("Content-Security-Policy", "X-Content-Type-Options",
               "X-Frame-Options", "Referrer-Policy")
    # No source-level fallback: see _api_client's docstring. This test asserts on real
    # response headers or it fails.
    c, api = _api_client(raise_server_exceptions=False)

    # TestClient runs the real ASGI app through the real Starlette middleware stack, which
    # is the layer under test. It does not exercise uvicorn's own transport-level error
    # paths (a crash below ASGI), so those stay unverified by this test.
    if not hasattr(api.app, "_honesty_boom"):
        @api.app.get("/__honesty_boom")
        def _boom():                      # defined HERE, never in api.py
            raise RuntimeError("deliberate unhandled exception (test_honesty)")
        api.app._honesty_boom = True

    expected = [h for h in HEADERS if h != "Content-Security-Policy" or api._CSP]
    assert len(expected) == 4, "CSP_POLICY is empty in this environment; run without it"
    ok = c.get("/config")
    assert ok.status_code == 200, f"/config returned {ok.status_code}; no 200 path exercised"
    boom = c.get("/__honesty_boom")
    assert boom.status_code == 500, f"throwing route returned {boom.status_code}, not 500"
    for resp, label in ((ok, "200 /config"), (boom, "500 /__honesty_boom")):
        for h in expected:
            assert h in resp.headers, f"{label} is missing {h}"
    for h in expected:
        assert ok.headers[h] == boom.headers[h], f"{h} differs between the 200 and the 500"
    assert "Traceback" not in boom.text and "RuntimeError" not in boom.text, \
        f"the 500 body leaks internals: {boom.text[:200]}"


# 14 — the repo-root page is a fixture-driven mock-up and has to say so on its face.
def test_repo_root_demo_declares_itself_a_demo():
    src = (REPO_ROOT / "index.html").read_text(encoding="utf-8")
    for phrase in ("This is a static offline demo. Nothing here is research output.",
                   "hard-coded fixtures", "not citations"):
        assert phrase in src, f"repo-root index.html lost the demo disclaimer: {phrase!r}"
    body = src.split("<body>", 1)[-1]
    assert "This is a static offline demo" in body, "disclaimer is not inside <body>"


# ---------------------------------------------------------------------------
# Round 3. Three fixes landed in the Residue phase; each gets a guard that would have
# gone red before it, plus the first coverage of the ST-0.3.1 bind guard, which until now
# no test in the backend suite touched at all.
# ---------------------------------------------------------------------------

# 15 — pins what SHIPPED in the repo-root demo, not what was requested of it. The ask was
#      to delete the confidence scalar outright, and `grep -in confidence index.html`
#      returns nothing, so the strongest true statement is the strongest one available:
#      the file contains no confidence field, no confidence arithmetic and no confidence
#      prose. (app/frontend/index.html is currently also clean, but it is covered by the
#      repo-wide walk in test 8(d) rather than pinned here.)
def test_repo_root_demo_has_no_confidence_field_at_all():
    src = (REPO_ROOT / "index.html").read_text(encoding="utf-8")
    hits = [(i, ln.strip()) for i, ln in enumerate(src.splitlines(), 1)
            if CONFIDENCE_RE.search(ln)]
    assert not hits, \
        f"repo-root index.html reintroduced a confidence field (it has no schema to preserve): {hits}"


def _sources_reaching_export(g, p):
    """The graph sources that a real export of `p` will actually put into source_urls —
    mirrors engines._gather's node -> edge -> evidence -> source walk. Read-only."""
    ev = {c.id: c for c in g.evidence}
    edges = {e.target: e for e in g.edges}
    sids = set()
    for nid in p.node_sequence:
        e = edges.get(nid)
        for eid in (e.evidence_ids if e else []):
            c = ev.get(eid)
            if c:
                sids.add(c.source_id)
    return [s for s in g.sources if s.id in sids]


# A URL nothing in this repo seeds, so its appearance in a contract can only mean it was
# passed through byte-for-byte by _render_source.
REAL_URL = "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-207.pdf"


# 16 — the contract body is a second egress, and the one test 11 used to document as NOT
#      covered. api.py hands output_contract to the client verbatim, so a machine consumer
#      reading source_urls must get the same substitution the markdown gets — and must NOT
#      get a real citation destroyed in the process. Both halves run through a real export.
def test_contract_source_urls_redact_fixtures_but_pass_real_urls_through(orc):
    s, g, p, _ = _full_path(orc)
    # The mutation below is only meaningful if export() reads this very object.
    assert orc.store.graph_for_session(s.id) is g, \
        "the store returns a copy; mutating this graph would prove nothing about export()"
    reaching = _sources_reaching_export(g, p)
    fixtures = [src for src in reaching if engines._FIXTURE_HOST in src.url]
    assert fixtures, ("no seeded fixture source reaches this export; the redaction half of "
                      "this test would hold vacuously")

    def contract_urls():
        return orc.export(s.id, p.id, ArtifactType.RESEARCH_BRIEF,
                          acknowledge_clarifications=True).output_contract["source_urls"]

    urls = contract_urls()
    assert urls, "the export contract carried no source_urls at all — nothing was proved"
    assert not [u for u in urls if engines._FIXTURE_HOST in u], \
        f"a raw seeded fixture URL egresses in the contract body: {urls}"
    assert engines.FIXTURE_SOURCE_TEXT in urls, \
        f"fixtures were dropped from the contract silently rather than labelled: {urls}"

    victim, original = fixtures[0], fixtures[0].url
    try:
        victim.url = REAL_URL          # a genuine citation on an otherwise identical export
        after = contract_urls()
    finally:
        victim.url = original
    assert REAL_URL in after, \
        f"a real source URL was redacted or mangled by the fixture guard: {after}"
    assert not [u for u in after if engines._FIXTURE_HOST in u], \
        f"the remaining fixtures leaked once a real URL was present: {after}"


# ---------------------------------------------------------------------------
# ST-0.3.1 bind guard. `grep -rl "_is_loopback\|AUTH_DISABLED" tests/` returned nothing
# before these three tests: the default could have been reverted to 0.0.0.0, or the guard
# deleted outright, and all 69 tests would still have passed.
# ---------------------------------------------------------------------------

MAIN_PY = REPO_ROOT / "app/backend/radicalgraph/__main__.py"


@contextlib.contextmanager
def _env(**kv):
    """Set/unset env vars for the duration of the block, restoring exactly what was there."""
    old = {k: os.environ.get(k) for k in kv}
    try:
        for k, v in kv.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})
        yield
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})


@contextlib.contextmanager
def _stub_uvicorn():
    """Yields a list that records uvicorn.run(*a, **k) calls instead of serving. This is
    what keeps the bind tests hermetic: no socket is opened on any path they drive, and the
    module imports even where uvicorn is not installed. The real attribute is restored."""
    real_mod = sys.modules.get("uvicorn")
    mod = real_mod if real_mod is not None else types.ModuleType("uvicorn")
    had_run = hasattr(mod, "run")
    real_run = getattr(mod, "run", None)
    calls = []
    mod.run = lambda *a, **k: calls.append((a, k))
    sys.modules["uvicorn"] = mod
    try:
        yield calls
    finally:
        if real_mod is None:
            sys.modules.pop("uvicorn", None)
        elif had_run:
            mod.run = real_run
        else:
            del mod.run


def _run_main():
    """Execute __main__.py exactly as `python -m radicalgraph` does. Only safe inside
    _stub_uvicorn(). Emits runpy's "found in sys.modules" RuntimeWarning because test 17
    already imported the module — expected here and harmless: the module body is pure
    definitions plus the guard, and the bind it would reach is the stub."""
    runpy.run_module("radicalgraph.__main__", run_name="__main__")


# 17 — loopback classification, the whole decision the guard rests on.
def test_main_is_loopback_classification():
    with _stub_uvicorn():
        main = importlib.import_module("radicalgraph.__main__")
    # Imported as a submodule, so the `if __name__ == "__main__"` block did not run.
    assert main.__name__ == "radicalgraph.__main__", \
        f"module imported under {main.__name__!r}; the bind block may have executed"
    for h in ("127.0.0.1", "127.1.2.3", "localhost", "LOCALHOST", "localhost.", "::1", "[::1]"):
        assert main._is_loopback(h) is True, f"{h!r} must be classified loopback"
    # Fail-closed: anything not provably loopback, including names it refuses to resolve.
    for h in ("0.0.0.0", "::", "192.168.1.5", "10.0.0.1", "0:0:0:0:0:0:0:0",
              "localhost.evil.example.net", "not a host", ""):
        assert main._is_loopback(h) is False, f"{h!r} must NOT be classified loopback"


# 18 — the default. Asserted twice: on the source expression (so a constant renamed or
#      moved still has to be 127.0.0.1) and on what uvicorn is actually handed with $HOST
#      unset (so a default that never reaches the bind call cannot pass).
def test_main_default_bind_host_is_loopback():
    tree = ast.parse(MAIN_PY.read_text(encoding="utf-8"))
    defaults = []
    for n in ast.walk(tree):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr == "get" and len(n.args) == 2
                and isinstance(n.args[0], ast.Constant) and n.args[0].value == "HOST"):
            assert isinstance(n.args[1], ast.Constant), \
                "the HOST default is no longer a literal; this assertion can no longer see it"
            defaults.append(n.args[1].value)
    assert defaults == ["127.0.0.1"], \
        f"__main__.py's default bind host is {defaults}, not ['127.0.0.1']"

    with _stub_uvicorn() as calls, _env(HOST=None, AUTH_DISABLED=None, PORT="8080"):
        _run_main()
    assert len(calls) == 1, f"uvicorn.run called {len(calls)} times with no $HOST set"
    assert calls[0][1].get("host") == "127.0.0.1", \
        f"with $HOST unset the app binds {calls[0][1].get('host')!r}, not 127.0.0.1"


# 19 — the guard itself: fail-closed on a world-facing bind while every route is
#      unauthenticated, and — equally load-bearing — NOT a blanket ban, or the documented
#      Cloud Run path (HOST=0.0.0.0 with auth enforced) would be dead.
def test_main_refuses_non_loopback_bind_only_while_auth_is_disabled():
    for host in ("0.0.0.0", "::", "192.168.1.5", "not-a-host"):
        with _stub_uvicorn() as calls, _env(HOST=host, AUTH_DISABLED="1"):
            with pytest.raises(SystemExit) as ei:
                _run_main()
        assert ei.value.code == 2, \
            f"HOST={host} + AUTH_DISABLED=1 exited {ei.value.code}, not 2"
        assert not calls, f"uvicorn.run was reached for HOST={host} despite the guard"

    # auth enforced: the container path must still start, on the same non-loopback host.
    with _stub_uvicorn() as calls, _env(HOST="0.0.0.0", AUTH_DISABLED=None, PORT="8080"):
        _run_main()
    assert len(calls) == 1 and calls[0][1].get("host") == "0.0.0.0", \
        "the guard blocks the Cloud Run path (HOST=0.0.0.0 with auth enforced) too"

    # loopback + bypass is the local dev path and must be untouched by the guard.
    with _stub_uvicorn() as calls, _env(HOST="127.0.0.1", AUTH_DISABLED="1", PORT="8080"):
        _run_main()
    assert len(calls) == 1 and calls[0][1].get("host") == "127.0.0.1", \
        "the guard blocks local dev (loopback + AUTH_DISABLED=1)"


# ---------------------------------------------------------------------------
# The Wire phase. Everything above this line reads the MARKDOWN a renderer produced. Two
# changes landed on the JSON instead, and neither had a guard of any kind:
#   - ExportService.clarify stopped consulting NodeStatus, so the pre-export questions are
#     now unconditional;
#   - api._wire_graph strips `status` and `confidence` off every node and edge before a
#     graph crosses the HTTP boundary.
# All 74 tests passed with `"status": "sourced"` in the body of POST /sessions/{sid}/expand,
# next to a UI pill that read "hypothesis" for the same node. Markdown-only coverage is why.
# ---------------------------------------------------------------------------

API_PY = REPO_ROOT / "app/backend/radicalgraph/api.py"


def _mixed_status_paths(orc):
    """A graph carrying BOTH a SOURCED and a HYPOTHESIS non-center node, plus a one-hop
    path through each. The two asserts are the point: if the seeded corpus or the
    synthesizer ever stops producing both statuses there is nothing left to compare, and
    every "the two are identical" assertion below would hold for the empty reason. Fail
    loudly there rather than pass vacuously here."""
    s = orc.create_session(PROMPT)
    orc.anchor(s.id); orc.approve_intent(s.id, approved=True)
    g = orc.expand(s.id)
    center = [n for n in g.nodes if n.type == NodeType.CENTER][0]
    others = [n for n in g.nodes if n.type != NodeType.CENTER]
    sourced = [n for n in others if n.status == NodeStatus.SOURCED]
    hypo = [n for n in others if n.status == NodeStatus.HYPOTHESIS]
    seen = sorted({n.status.value for n in others})
    assert sourced, f"no SOURCED direction in the graph; statuses present: {seen}"
    assert hypo, f"no HYPOTHESIS direction in the graph; statuses present: {seen}"
    return (s, g, (orc.save_path(g.id, [center.id, sourced[0].id]), sourced[0]),
            (orc.save_path(g.id, [center.id, hypo[0].id]), hypo[0]))


# 20 — the clarification is UNCONDITIONAL. A status-gated question is a sourcedness oracle:
#      its ABSENCE tells the caller "this direction is already validated", which is the same
#      unearned trust claim ST-0.2.2 stripped out of the markers, arriving through the
#      dialog instead. So the questions for a SOURCED direction and for an evidence-free one
#      must be byte-identical, not merely both non-empty.
def test_clarify_is_identical_for_sourced_and_hypothesis_paths(orc):
    s, g, (sp, sn), (hp, hn) = _mixed_status_paths(orc)
    assert sn.status != hn.status, "the two paths ended up on the same status"
    qs_sourced = orc.clarify_export(s.id, sp.id)
    qs_hypothesis = orc.clarify_export(s.id, hp.id)
    assert qs_sourced, "clarify() asked nothing for the sourced path — there is no gate at all"
    assert qs_sourced == qs_hypothesis, (
        f"clarify() branches on NodeStatus — {sn.status.value} path asked {qs_sourced}, "
        f"{hn.status.value} path asked {qs_hypothesis}")
    assert engines.ExportService.CLARIFY_UNVALIDATED in qs_sourced, \
        f"the unvalidated-hypothesis question is gone; clarify() now asks: {qs_sourced}"


def _api_client(raise_server_exceptions: bool = True):
    """(TestClient over the REAL app, api module). Raises rather than degrading.

    This helper used to catch the import failure, print an UNVERIFIED-BEHAVIOURALLY line and
    return (None, None); every caller then returned early and reported PASS. api.py could
    not be imported under the documented runner (`python3 run_tests.py`, python3 = 3.9)
    because a PEP 604 `str | None` inside a pydantic model is evaluated at class creation
    regardless of `from __future__ import annotations`, raising
    `TypeError: Unable to evaluate type annotation 'str | None'`. So the HTTP honesty tests
    never issued a request, on any run, while printing green.

    api.py now spells those `Optional[...]` (with a comment in the file saying why), the
    degradation lines are gone from the runner output, and the fallback would from here on
    only hide a regression of exactly that kind. A hard failure is the correct behaviour:
    these tests assert on real response bodies, and "the wire is clean" is not a claim a
    source-level string check can make. Do not reintroduce a fallback — if this raises,
    make api.py importable on the documented interpreter instead.
    """
    try:
        from fastapi.testclient import TestClient
        from radicalgraph import api
    except Exception as exc:            # noqa: BLE001 — escalated, never swallowed
        raise AssertionError(
            f"the HTTP layer is not exercisable: {type(exc).__name__}: {exc}. This test "
            "asserts on real response bodies and has NO source-level fallback by design "
            "(see _api_client). Fix the import — most likely a PEP 604 union reintroduced "
            "into a pydantic model in api.py — rather than weakening the test.") from exc
    return TestClient(api.app, raise_server_exceptions=raise_server_exceptions), api


def _http_pair_session(c):
    """create -> anchor -> approve -> expand over the real ASGI app. Returns (sid, body)."""
    r = c.post("/sessions", json={"prompt": PROMPT})
    assert r.status_code == 201, f"POST /sessions -> {r.status_code} {r.text}"
    sid = r.json()["session_id"]
    assert c.post(f"/sessions/{sid}/anchor").status_code == 200
    assert c.put(f"/sessions/{sid}/anchor", json={"approved_by_user": True}).status_code == 200
    r = c.post(f"/sessions/{sid}/expand")
    assert r.status_code == 200, f"POST /expand -> {r.status_code} {r.text}"
    return sid, r.json()


# 21 — the HTTP surface must not branch either. A client that can POST /exports twice and
#      read 201-vs-409 has the same oracle test 20 closes at the orchestrator, so the two
#      paths have to come back with an identical status code AND an identical body.
def test_http_export_without_acknowledgement_does_not_branch_on_status():
    c, api = _api_client()
    with _env(AUTH_DISABLED="1"):
        sid, _ = _http_pair_session(c)
        g = api.ORC.store.graph_for_session(sid)
        # The wire deliberately no longer carries status (test 22), so the split is read off
        # the server-side model — the very field the client is not allowed to see.
        center = [n for n in g.nodes if n.type == NodeType.CENTER][0]
        others = [n for n in g.nodes if n.type != NodeType.CENTER]
        picks = {}
        for st in (NodeStatus.SOURCED, NodeStatus.HYPOTHESIS):
            match = [n for n in others if n.status == st]
            assert match, (f"no {st.value} direction reached the HTTP graph; statuses present: "
                           f"{sorted({n.status.value for n in others})}")
            picks[st.value] = match[0]
        codes, bodies = {}, {}
        for label, node in picks.items():
            r = c.post(f"/graphs/{g.id}/paths",
                       json={"node_sequence": [center.id, node.id]})
            assert r.status_code == 201, f"POST /paths -> {r.status_code} {r.text}"
            r = c.post("/exports", json={"session_id": sid, "path_ids": [r.json()["path_id"]],
                                         "artifact_type": "research_brief"})
            codes[label], bodies[label] = r.status_code, r.json()
        # Order matters. Equal-but-201 is the gate being gone, not an oracle, and the body
        # comparison below is only meaningful for the 409 — two successful exports of two
        # different paths differ legitimately (distinct export_id and content).
        assert codes["sourced"] == codes["hypothesis"], (
            "POST /exports discloses node status: "
            f"sourced -> {codes['sourced']}, hypothesis -> {codes['hypothesis']}")
        assert codes["sourced"] == 409, (
            f"an unacknowledged export returned {codes['sourced']} for both paths, not the 409 "
            "clarification — the pre-export gate is gone rather than unconditional")
        assert bodies["sourced"] == bodies["hypothesis"], (
            f"the 409 bodies differ by node status:\n sourced -> {bodies['sourced']}\n"
            f" hypothesis -> {bodies['hypothesis']}")


# Fields app/frontend/index.html actually reads off a node and off an edge. Read out of the
# page, not guessed — node: `n.type==="center"`, `wrap(n.label,13)`, `n.layout_orbit===2`,
# `doPursue(n.id)`; edge: `edgeByTarget[e.target]=e`,
# `e.evidence_ids||[]`, `e.rationale`, `e.why_pursue`, `e.conflict_flag`.
# test_ui_wire_field_list_is_grounded_in_the_frontend re-derives that from the file on every
# run, so the list cannot rot into fields nobody reads (which would make the "still present"
# half of test 22 protect nothing).
# `ring` and `novelty_class` left this list in the Live round: they are now BANNED rather
# than required, and index.html reads `layout_orbit` — a pure function of array position —
# in their place. See test_wire_drops_ring_and_novelty_class_for_layout_orbit.
UI_NODE_FIELDS = ("id", "label", "type", "layout_orbit")
UI_EDGE_FIELDS = ("target", "rationale", "why_pursue", "evidence_ids", "conflict_flag")
# Phase 0 retracts all four across the wire: `status` is an unearned provenance claim and
# `confidence` a fabricated scalar. models.py deliberately KEEPS them (see _wire_graph's
# docstring and test_snapshot_is_deliberately_not_wire_stripped).
# `ring` and `novelty_class` join them in the Live round. On the OFFLINE fixture path they
# really are static _LENSES constants — which is why five verification rounds let them
# through — but the app ships RESEARCH_PROVIDER=live, and on that path synthesis.SCHEMA
# makes the MODEL emit ring, novelty_class and evidence_ids in one object per direction.
# Measured through the shipped strip on a live-path graph, the pair was injective into
# NodeStatus: a full oracle. models.py still carries both, and so does the snapshot.
BANNED_WIRE_FIELDS = ("status", "confidence", "ring", "novelty_class")
# The same retraction, on the two collections the Round 4 guard never walked. `evidence[]`
# carries EvidenceCard.confidence and `sources[]` carries ResearchSource.quality_score and
# .trust_tag — the fabricated 0.85 and the "research_untrusted" label. The Round 4 body
# check serialized only {"nodes":..., "edges":...} and searched it for '"status"', so a
# trust scalar riding out on either of those two lists was invisible to it by construction.
# Every name here is banned ANYWHERE in a graph payload, not just as a top-level item key.
BANNED_ANYWHERE = ("status", "confidence", "quality_score", "trust_tag")


def test_ui_wire_field_list_is_grounded_in_the_frontend():
    src = (REPO_ROOT / "app/frontend/index.html").read_text(encoding="utf-8")
    for f in UI_NODE_FIELDS + UI_EDGE_FIELDS:
        assert re.search(rf"\.{f}\b", src), \
            f"index.html never reads .{f} — test 22 is guarding a field the UI does not use"
    for f in BANNED_WIRE_FIELDS:
        assert not re.search(rf"\bn\.{f}\b|\be\.{f}\b", src), \
            f"index.html reads .{f} off a node/edge, which the wire no longer sends"


def _assert_wire_body(d: dict, who: str) -> None:
    nodes, edges = d.get("nodes"), d.get("edges")
    assert nodes and edges, f"{who} carried no nodes/edges; every assertion here would be vacuous"
    for kind, items, needed in (("node", nodes, UI_NODE_FIELDS), ("edge", edges, UI_EDGE_FIELDS)):
        for item in items:
            for f in BANNED_WIRE_FIELDS:
                assert f not in item, f"{who} leaks {kind}.{f} = {item.get(f)!r}"
            for f in needed:
                assert f in item, f"{who} dropped {kind}.{f}, which index.html reads"
    # Key-level checks above see only the top level of each item. This one is the whole
    # serialized subtree, so a trust field re-added nested inside a node/edge still trips.
    blob = json.dumps({"nodes": nodes, "edges": edges})
    for f in BANNED_WIRE_FIELDS:
        assert f'"{f}"' not in blob, f"{who} carries a nested {f!r} key on a node or edge"
    # ...and the WHOLE payload, which is where evidence[] and sources[] live. Scoping the
    # dump to nodes+edges (as Round 4 did) is what let EvidenceCard.confidence and
    # ResearchSource.quality_score/trust_tag cross unnoticed.
    whole = json.dumps(d)
    for f in BANNED_ANYWHERE:
        assert f'"{f}"' not in whole, \
            f"{who} carries a {f!r} key somewhere in the payload (evidence[]/sources[] count)"


def _real_wire_graph():
    """The actual `_wire_graph` from api.py, compiled out of the file and handed back as a
    live function. NOT a reimplementation — the body executed is the shipped body. It exists
    because the HTTP layer above it cannot be imported on every interpreter (see
    _api_client), while the strip itself has to be guarded on all of them."""
    tree = ast.parse(API_PY.read_text(encoding="utf-8"))
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_wire_graph"]
    assert len(fns) == 1, f"api.py defines {len(fns)} _wire_graph functions; the strip moved"
    ns = {"to_dict": to_dict}
    exec(compile(ast.Module(body=fns, type_ignores=[]), str(API_PY), "exec"), ns)
    return ns["_wire_graph"]


# 22 — the leak this whole round exists to close, guarded on the real function body without
#      needing the web framework. The first two asserts are the non-vacuity tripwire: the
#      MODEL must still carry both fields, or "the wire does not have them" would be a
#      statement about models.py rather than about the strip.
def test_wire_graph_strips_trust_fields_and_keeps_the_ui_fields(orc):
    s, g, p, _ = _full_path(orc)
    raw = to_dict(g)
    assert all("status" in n and "confidence" in n for n in raw["nodes"]), \
        "the model stopped carrying node.status/confidence; this proves nothing about the wire"
    assert all("confidence" in e for e in raw["edges"]), \
        "the model stopped carrying edge.confidence; this proves nothing about the wire"
    # Same tripwire for the two collections the Round 4 guard never walked: if the MODEL
    # stopped carrying these, BANNED_ANYWHERE would be satisfied by models.py rather than
    # by the strip, and the evidence[]/sources[] half of _assert_wire_body would be vacuous.
    assert raw["evidence"] and raw["sources"], \
        "the graph carried no evidence/sources; the evidence[]/sources[] strip is unproved here"
    assert all("confidence" in c for c in raw["evidence"]), \
        "the model stopped carrying evidence.confidence; this proves nothing about the wire"
    assert all("quality_score" in s and "trust_tag" in s for s in raw["sources"]), \
        "the model stopped carrying source.quality_score/trust_tag; this proves nothing"
    _assert_wire_body(_real_wire_graph()(g), "api._wire_graph(graph)")


# Every route whose response body contains graph nodes. A strip that only one of them calls
# is not a strip: POST /pursue returns a freshly synthesized graph exactly like /expand does.
GRAPH_ROUTES = ("expand", "get_graph", "pursue", "prune", "reanchor", "undo")


# 23 — ...and the routes must actually go through it. Test 22 proves the function strips;
#      this proves nothing returns a graph around it. Structural, because a route added in
#      Phase 1 will be read by whoever edits api.py, not by a request this suite makes.
def test_every_graph_returning_route_goes_through_the_wire_strip():
    tree = ast.parse(API_PY.read_text(encoding="utf-8"))
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    missing = [r for r in GRAPH_ROUTES + ("snapshot",) if r not in fns]
    assert not missing, f"api.py no longer defines {missing}; a renamed route escapes this check"

    def called_names(node):
        return {c.func.id for c in ast.walk(node)
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}

    for name in GRAPH_ROUTES:
        rets = [r for r in ast.walk(fns[name]) if isinstance(r, ast.Return) and r.value is not None]
        assert rets, f"api.{name}() returns nothing; this check can no longer see its body"
        for r in rets:
            assert "_wire_graph" in called_names(r), \
                f"api.{name}() returns a graph without _wire_graph(): line {r.lineno}"
    assert "_wire_graph" not in called_names(fns["snapshot"]), \
        "GET /sessions/{sid}/snapshot was routed through the wire strip; see test 24"


# 24 — the documented exclusion, asserted rather than trusted to a docstring. This is NOT a
#      leak: codecs.restore_graph does `NodeStatus(n["status"])` and `e["confidence"]` with
#      no default, so a stripped snapshot does not degrade a restored project — it raises
#      KeyError and the restore fails outright.
def test_snapshot_is_deliberately_not_wire_stripped(orc):
    s, g, p, _ = _full_path(orc)
    snap = persistence.snapshot(orc.store.intents[s.id], g, [p])
    nodes, edges = snap["graph"]["nodes"], snap["graph"]["edges"]
    assert nodes and edges, "the snapshot carried no nodes/edges; nothing was proved"
    assert all("status" in n and "confidence" in n for n in nodes), \
        "snapshot nodes lost status/confidence — codecs.restore_graph will KeyError on restore"
    assert all("confidence" in e for e in edges), \
        "snapshot edges lost confidence — codecs.restore_graph will KeyError on restore"
    # ...and it must actually RESTORE, not merely contain the keys. This is the assertion an
    # over-eager future strip breaks: restore_graph does NodeStatus(n["status"]),
    # NodeType(n["type"]) and e["confidence"] with no defaults, so a wire-stripped snapshot
    # raises KeyError (fields removed) or ValueError (type collapsed to "direction").
    _, restored, _ = persistence.restore(snap)
    assert {n.id: (n.status, n.type, n.confidence) for n in restored.nodes} == \
           {n.id: (n.status, n.type, n.confidence) for n in g.nodes}, \
        "the snapshot no longer round-trips node status/type/confidence"
    assert {e.id: e.confidence for e in restored.edges} == \
           {e.id: e.confidence for e in g.edges}, \
        "the snapshot no longer round-trips edge confidence"


# 25 — the same two guards through the real ASGI app, end to end, on the two routes a client
#      actually reads a graph from, plus the snapshot exclusion on its real endpoint.
def test_http_graph_bodies_are_stripped_and_snapshot_is_not():
    c, api = _api_client()
    with _env(AUTH_DISABLED="1"):
        sid, body = _http_pair_session(c)
        _assert_wire_body(body, "POST /sessions/{sid}/expand")
        gid = body["id"]
        r = c.get(f"/graphs/{gid}")
        assert r.status_code == 200, f"GET /graphs/{{gid}} -> {r.status_code} {r.text}"
        _assert_wire_body(r.json(), "GET /graphs/{gid}")
        # The raw response text, not the parsed dict: `status` appears on no other entity in
        # a graph payload, so its presence anywhere in the body is the leak. The full
        # raw-text sweep across every graph-returning route lives in test 28.
        assert '"status"' not in r.text, \
            f"GET /graphs/{{gid}} body contains a status field: {r.text[:300]}"

        snap = c.get(f"/sessions/{sid}/snapshot")
        assert snap.status_code == 200, f"GET /snapshot -> {snap.status_code} {snap.text}"
        snodes = snap.json()["graph"]["nodes"]
        assert snodes, "the snapshot endpoint returned no nodes"
        assert all("status" in n and "confidence" in n for n in snodes), \
            "GET /sessions/{sid}/snapshot was wire-stripped; project restore depends on those fields"
        # The endpoint's own body must restore. Containing the keys is not the requirement;
        # being a usable save file is, and that is what makes this exclusion deliberate
        # rather than a leak somebody forgot to close.
        server_graph = api.ORC.store.graph_for_session(sid)
        _, restored, _ = persistence.restore(snap.json())
        assert {n.id: (n.status, n.type) for n in restored.nodes} == \
               {n.id: (n.status, n.type) for n in server_graph.nodes}, \
            "GET /sessions/{sid}/snapshot no longer restores to the server-side graph"


# ---------------------------------------------------------------------------
# The Close phase. Every test above that touches HTTP now really touches HTTP (see
# _api_client). These four guard what the key-level checks structurally could not see.
# ---------------------------------------------------------------------------

def _http_expanded(c, api):
    """(sid, wire body, server-side Graph) from a real request cycle, with the internal
    sourced/hypothesis split resolved off the MODEL — the field the client may not see."""
    sid, body = _http_pair_session(c)
    g = api.ORC.store.graph_for_session(sid)
    assert g is not None, f"no server-side graph for session {sid}"
    return sid, body, g


def _status_split(g):
    """(sourced nodes, hypothesis nodes) among the non-centre nodes, or a loud failure.

    A vacuous pass here is the exact failure mode this epic is about: if the seeded corpus
    or the synthesizer ever stops producing both statuses, "the wire cannot tell them
    apart" becomes true because there is nothing to tell apart. Fail instead."""
    others = [n for n in g.nodes if n.type != NodeType.CENTER]
    seen = sorted({n.status.value for n in others})
    sourced = [n for n in others if n.status == NodeStatus.SOURCED]
    hypo = [n for n in others if n.status == NodeStatus.HYPOTHESIS]
    assert sourced, f"no SOURCED direction in the graph; statuses present: {seen}"
    assert hypo, f"no HYPOTHESIS direction in the graph; statuses present: {seen}"
    return sourced, hypo


# 26 — node.type was an oracle, not a structural label. engines.py picks BOTH from the same
#      predicate `sourced = bool(c.evidence_ids)`: type is HYPOTHESIS exactly when status is
#      HYPOTHESIS, and adjacent/unknown exactly when status is SOURCED or NEEDS_REVIEW. So
#      shipping `type` while stripping `status` republished `bool(evidence_ids)` — the whole
#      bit Phase 0 retracts — under another name. The Round 4 checks could not see it: they
#      asked whether the KEY "status" was present on an item, and `type` is a different key
#      the UI legitimately reads. This asserts the mapping wire.type -> NodeStatus is NOT
#      injective: every non-centre node reports the same `type` whatever its status.
def test_wire_node_type_is_not_a_status_oracle():
    c, api = _api_client()
    with _env(AUTH_DISABLED="1"):
        sid, body, g = _http_expanded(c, api)
        sourced, hypo = _status_split(g)
        # Non-vacuity, and the reason this test exists: INTERNALLY the two still differ by
        # NodeType. If models.py ever stopped differentiating, a collapsed wire would prove
        # nothing about the strip.
        internal = {n.status.value: sorted({x.type.value for x in ns})
                    for n, ns in ((sourced[0], sourced), (hypo[0], hypo))}
        assert not set(internal["sourced"]) & set(internal["hypothesis"]), (
            "the MODEL no longer distinguishes NodeType by status "
            f"({internal}); the wire collapse below would be vacuous")

        wire = {n["id"]: n for n in body["nodes"]}
        assert set(wire) == {n.id for n in g.nodes}, \
            "the wire nodes do not correspond 1:1 to the model nodes; the pairing is unsound"
        centres = [n for n in body["nodes"] if n["type"] == "center"]
        assert len(centres) == 1, f"expected exactly one centre on the wire, got {len(centres)}"

        by_status = {}
        for n in [x for x in g.nodes if x.type != NodeType.CENTER]:
            by_status.setdefault(n.status.value, set()).add(wire[n.id]["type"])
        reported = {k: sorted(v) for k, v in by_status.items()}
        collapsed = {t for ts in by_status.values() for t in ts}
        assert len(collapsed) == 1, (
            "wire node.type still partitions directions by internal NodeStatus — it is a "
            f"status oracle under another name: {reported}")

        only = collapsed.pop()
        assert only != "center", "a non-centre node reports type 'center'"
        assert only not in {t.value for t in NodeType}, (
            f"the collapsed wire type {only!r} is a NodeType member. Every NodeType name "
            "(adjacent / unknown / hypothesis / spec_candidate) encodes a claim about "
            "whether evidence was found, so reusing one re-asserts the claim instead of "
            "withdrawing it, and a client can read it back as a model classification.")
        # The same collapse on the second route a client reads a graph from — a strip
        # applied in one handler and not the other is not a strip.
        r = c.get("/graphs/" + body["id"])
        assert r.status_code == 200, f"GET /graphs/{{gid}} -> {r.status_code} {r.text}"
        others = [n["type"] for n in r.json()["nodes"] if n["type"] != "center"]
        assert others and set(others) == {only}, \
            f"GET /graphs/{{gid}} reports node types {sorted(set(others))}, not just {only!r}"


# 27 — rewritten for what SHIPPED. The previous version of this test asserted that the wire
#      still CARRIED `ring` and `novelty_class` and that the pair was merely non-injective
#      into NodeStatus. That assertion was correct on the fixture path it ran on and wrong
#      about the app: api._wire_graph now drops both and emits `layout_orbit` instead, so a
#      test named for those two fields would be describing a wire that no longer exists.
#
#      What replaced them gets the guard the replacement actually needs. `layout_orbit` is
#      claimed to be a pure function of the node's POSITION among the non-centre nodes of
#      the returned array (1 + k%2), so this recomputes it from position — that is the
#      property that makes it inert, and it is stronger than any statistical statement:
#      a value computed from the index alone cannot depend on bool(evidence_ids) whatever
#      the corpus does. Non-injectivity into NodeStatus is asserted on top, because the
#      recomputation would still pass if `_wire_graph` ever ORDERED the array by status.
#
#      The live-path oracle proof for the two dropped fields is
#      test_live_synthesis_wire_has_no_surviving_status_oracle; this one runs on the offline
#      fixture path, where their absence is checked but their leak is not visible.
def test_wire_drops_ring_and_novelty_class_for_layout_orbit():
    c, api = _api_client()
    with _env(AUTH_DISABLED="1"):
        sid, body, g = _http_expanded(c, api)
        _status_split(g)      # loud non-vacuity: both statuses must be present to compare
        # Non-vacuity: the MODEL still carries both, so their absence below is the strip's
        # doing and not a statement about models.py. GraphNode.ring is 0 on the centre, so
        # the check is "the attribute exists", not "it is truthy".
        raw = {n["id"]: n for n in to_dict(g)["nodes"]}
        assert all("ring" in n and "novelty_class" in n for n in raw.values()), \
            "models.py stopped carrying node.ring/novelty_class; the strip proves nothing here"

        wire = {n["id"]: n for n in body["nodes"]}
        assert set(wire) == set(raw), "wire nodes do not correspond 1:1 to model nodes"
        for nid, n in wire.items():
            for gone in ("ring", "novelty_class"):
                assert gone not in n, \
                    f"the wire still carries node.{gone} = {n.get(gone)!r} on {nid}"
            assert "layout_orbit" in n, f"the wire dropped layout_orbit on {nid}, which index.html reads"
        # Nowhere in the payload either — not nested, not under another collection.
        whole = json.dumps(body)
        for gone in ("ring", "novelty_class"):
            assert f'"{gone}"' not in whole, \
                f"a {gone!r} key survives somewhere in the expand body: {whole[:300]}"

        # layout_orbit is exactly 1 + (position % 2) over the non-centre nodes in ARRAY
        # ORDER, and 0 on the centre. Recomputed here from the index alone.
        centres = [n for n in body["nodes"] if n["type"] == "center"]
        assert len(centres) == 1, f"expected exactly one centre on the wire, got {len(centres)}"
        assert centres[0]["layout_orbit"] == 0, \
            f"the centre reports layout_orbit {centres[0]['layout_orbit']!r}, not 0"
        others = [n for n in body["nodes"] if n["type"] != "center"]
        expected = [1 + (k % 2) for k in range(len(others))]
        assert [n["layout_orbit"] for n in others] == expected, (
            "layout_orbit is not 1 + (array position % 2) — it is no longer a pure function "
            f"of position, so it can carry a bit: {[n['layout_orbit'] for n in others]} "
            f"!= {expected}")

        # ...and it must not partition the directions by status either. Same weak-but-true
        # form the previous test used: at least one orbit value has to be shared by a
        # sourced and a hypothesis direction.
        buckets = {}
        for n in [x for x in g.nodes if x.type != NodeType.CENTER]:
            buckets.setdefault(wire[n.id]["layout_orbit"], set()).add(n.status.value)
        table = {str(k): sorted(v) for k, v in buckets.items()}
        assert any({"sourced", "hypothesis"} <= v for v in buckets.values()), (
            "every layout_orbit value on the wire maps to exactly one NodeStatus — the "
            "orbit bands are a status oracle the way ring was, and the browser draws them "
            f"as two visually distinct radii: {table}")


# Every route whose 200 body is a graph. `expand` and `get_graph` are the two a browser
# reads; the other four return a freshly synthesized or restored graph exactly the same way,
# and a strip that reaches only some of them is not a strip. test 23 proves each handler
# CALLS _wire_graph by reading api.py's AST; this drives them through the real ASGI app and
# reads the response bodies. (TestClient runs the app in-process — the assertion is about
# what the app serializes, not about anything uvicorn's transport does to it afterwards.)
def _drive_every_graph_route(c, sid, gid, node_ids):
    """{route label: response} for the five besides expand, each asserted 200 here."""
    out = {
        "GET /graphs/{gid}": c.get(f"/graphs/{gid}"),
        "POST /sessions/{sid}/prune/{nid}": c.post(f"/sessions/{sid}/prune/{node_ids[0]}"),
        "POST /sessions/{sid}/undo": c.post(f"/sessions/{sid}/undo"),
        "POST /sessions/{sid}/reanchor/{gid}": c.post(f"/sessions/{sid}/reanchor/{gid}"),
        "POST /sessions/{sid}/pursue/{nid}": c.post(f"/sessions/{sid}/pursue/{node_ids[1]}"),
    }
    for label, r in out.items():
        assert r.status_code == 200, f"{label} -> {r.status_code} {r.text}"
    return out


# 28 — the leak the Round 4 guard was shaped so it could not see. It did check "confidence",
#      but only inside a json.dumps of `{"nodes":..., "edges":...}` it rebuilt itself; the
#      one check it made against the raw body was '"status"' not in r.text. Neither reaches
#      evidence[] or sources[], so EvidenceCard.confidence (the fabricated 0.85 that test 1
#      bans from every rendered export), ResearchSource.quality_score and
#      ResearchSource.trust_tag all kept crossing HTTP while the guard read green. Verified:
#      with all three leaks reinstated, that guard's exact shape still returns clean.
#      This asserts against the RAW response text of every graph-returning route instead, so
#      a trust scalar cannot hide in a collection nobody thought to reconstruct.
def test_no_graph_route_body_contains_a_trust_scalar_anywhere():
    c, api = _api_client()
    with _env(AUTH_DISABLED="1"):
        sid, body, g = _http_expanded(c, api)
        gid = body["id"]
        # Non-vacuity part 1: the MODEL carries every banned name, so a clean body is the
        # strip's doing and not a statement about models.py.
        assert g.evidence and g.sources, \
            "the graph carried no evidence/sources; the evidence[]/sources[] half is vacuous"
        assert any(c_.confidence for c_ in g.evidence), \
            "no evidence card carries a confidence value; nothing was there to leak"
        assert any(s.quality_score for s in g.sources), \
            "no source carries a quality_score; nothing was there to leak"
        assert all(s.trust_tag for s in g.sources), \
            "no source carries a trust_tag; nothing was there to leak"
        assert any(n.confidence for n in g.nodes) and any(e.confidence for e in g.edges), \
            "no node/edge carries a confidence value; nothing was there to leak"

        node_ids = [n["id"] for n in body["nodes"] if n["type"] != "center"]
        assert len(node_ids) >= 2, "need two non-centre nodes to drive prune and pursue"
        responses = _drive_every_graph_route(c, sid, gid, node_ids)
        # Non-vacuity part 2: the expand body itself, plus at least one route that carries a
        # populated corpus. POST /pursue legitimately returns a graph with no evidence yet.
        checked = [("POST /sessions/{sid}/expand", json.dumps(body))]
        carried_corpus = bool(body.get("evidence")) and bool(body.get("sources"))
        for label, r in responses.items():
            checked.append((label, r.text))
            d = r.json()
            carried_corpus = carried_corpus or (bool(d.get("evidence")) and bool(d.get("sources")))
        assert carried_corpus, \
            "no graph route returned a populated evidence[]/sources[]; the sweep is vacuous"

        for label, text in checked:
            low = text.lower()
            for name in BANNED_ANYWHERE:
                assert name not in low, (
                    f"{label} body contains {name!r} — a trust signal Phase 0 retracts. "
                    "This is the RAW body, so it trips on a key, a nested key or prose: "
                    f"{text[max(0, low.find(name) - 120):low.find(name) + 120]}")
        # Guarding the strip must not have gutted the payload: the fields index.html reads
        # are still there on every one of these bodies.
        for label, r in responses.items():
            _assert_wire_body(r.json(), label)


# 29 — the fixture redaction AT THE API BOUNDARY, both directions. engines._render_source
#      already covered the export path, so the browser was safe, but any non-UI consumer of
#      GET /graphs/{gid} was handed providers.py's seeded example.org corpus as citations.
#      A redaction that ate real URLs would satisfy half of this and destroy provenance, so
#      both halves run through the same live endpoint on the same graph.
def test_http_graph_wire_redacts_fixture_urls_and_passes_a_real_url_through():
    c, api = _api_client()
    with _env(AUTH_DISABLED="1"):
        sid, body, g = _http_expanded(c, api)
        gid = body["id"]
        fixtures = [s for s in g.sources if engines._FIXTURE_HOST in (s.url or "")]
        assert fixtures, (f"no seeded {engines._FIXTURE_HOST} source reached this graph; the "
                          "redaction half of this test would hold vacuously — check providers.py")

        r = c.get(f"/graphs/{gid}")
        assert r.status_code == 200, f"GET /graphs/{{gid}} -> {r.status_code} {r.text}"
        assert engines._FIXTURE_HOST not in r.text, (
            f"a seeded {engines._FIXTURE_HOST} URL crosses the graph wire raw — a machine "
            f"consumer reads it as a citation: {r.text[:300]}")
        wire_urls = [s.get("url") for s in r.json()["sources"]]
        assert engines.FIXTURE_SOURCE_TEXT in wire_urls, (
            f"fixtures were dropped from the wire silently rather than labelled: {wire_urls}")
        # The boundary must redact a COPY. If it rewrote the stored model, the export path
        # and any restore would silently lose the real URL.
        assert engines._FIXTURE_HOST in (fixtures[0].url or ""), \
            "serializing the graph mutated the stored source URL"

        victim, original = fixtures[0], fixtures[0].url
        try:
            victim.url = REAL_URL      # a genuine citation on an otherwise identical graph
            r2 = c.get(f"/graphs/{gid}")
        finally:
            victim.url = original
        assert r2.status_code == 200, f"GET /graphs/{{gid}} -> {r2.status_code} {r2.text}"
        after = [s.get("url") for s in r2.json()["sources"]]
        assert REAL_URL in after, \
            f"a real source URL was redacted or mangled at the API boundary: {after}"
        assert REAL_URL in r2.text, "the real URL did not survive byte-for-byte in the body"
        assert engines._FIXTURE_HOST not in r2.text, \
            f"the remaining fixtures leaked once a real URL was present: {after}"


# ---------------------------------------------------------------------------
# The Live round (tests 30-33).
#
# Everything above this line runs on the OFFLINE fixture path, and so did every backend
# test that preceded it: run_tests.py:15 and conftest.py:9 delete RESEARCH_PROVIDER,
# GEMINI_API_KEY and ANTHROPIC_API_KEY, and no test imported `synthesis`. That is correct
# for hermeticity and it is also why `ring` survived five verification rounds — every "the
# wire is clean" assertion in this file was scoped to a mode the deployed app does not run.
# app/backend/.env sets RESEARCH_PROVIDER=live with a Gemini key and run.sh pip-installs
# python-dotenv, so config.provider_mode() returns "live" in production and every
# expand/pursue goes through synthesis.propose_directions, where _LENSES is never consulted.
#
# These tests build a LIVE-PATH graph with no network and no API key by replacing exactly
# one thing: synthesis.urllib_post, the module's only function that opens a socket (it is
# the default value of the documented `post_fn` seam — _BaseSynthesizer.__init__ does
# `self.post_fn = post_fn or urllib_post`, and orchestrator._build calls
# propose_directions() without a post_fn, so the module default IS the seam on the shipped
# path). Everything else is the real chain:
#   GeminiSynthesizer._request (real SYSTEM_PROMPT, real SCHEMA, real nonce envelope)
#     -> post_fn -> GeminiSynthesizer._parse -> synthesis._extract_json
#     -> synthesis._validate (real allowlist filter, real why_pursue fallback)
#     -> synthesis.propose_directions -> orchestrator._as_candidate
#     -> DistinctnessNoveltyScorer.score -> engines.GraphSynthesizer.synthesize
#     -> api._wire_graph (compiled out of the shipped file by _real_wire_graph)
#
# Scope, stated rather than implied: RETRIEVAL stays on the seeded corpus. It has to —
# RADICALGRAPH_NO_NETWORK makes search_backends refuse, which would leave an empty corpus
# and therefore nothing for any direction to cite, and "no direction is sourced" is the
# vacuous pass this epic exists to prevent. So these tests pair live SYNTHESIS with offline
# RETRIEVAL. That is the half that matters: `ring`, `novelty_class` and `evidence_ids` are
# all emitted by the synthesizer, and the retrieval backend cannot change which of them the
# model chose. What the corpus does change is the TEXT of the evidence cards, and the
# claims made about evidence[]/sources[] below are scoped to values retrieval produced,
# whatever produced them.
# ---------------------------------------------------------------------------

# Five keywords that hit four different providers.py corpus keys (identity / injection /
# audit / egress), so the live fixture has a corpus worth citing selectively. IntentEngine
# keeps only the first five non-stop words, so the prompt is exactly those five.
LIVE_PROMPT = "Agents audit egress identity injection"
# Never sent anywhere: the transport is replaced before any synthesizer is built. Chosen so
# it matches none of audit._SECRET_PATTERNS, i.e. it cannot alter what the audit log stores.
LIVE_API_KEY = "not-a-real-key-local-test-only"

_EVIDENCE_BLOCK_RE = re.compile(
    r"<<RG-EVIDENCE-([0-9a-f]+)>>\n(.*?)\n<<END-RG-EVIDENCE-\1>>", re.S)


def _ids_offered_to_the_model(body: dict) -> list[str]:
    """The evidence ids the REAL prompt builder put in the user slot of this request.

    The stub answers with ids it reads back out of the prompt it was handed, rather than
    ids the test made up: that is what a model does, and it means synthesis._validate's
    allowlist filter is genuinely exercised instead of being bypassed by a lucky constant.
    """
    slot = body["input"][0]["text"]
    m = _EVIDENCE_BLOCK_RE.search(slot)
    assert m, f"no nonce-delimited evidence envelope in the user slot: {slot[:400]}"
    items = json.loads(m.group(2))
    assert isinstance(items, list) and items, f"empty evidence envelope: {m.group(2)[:200]}"
    return [i["id"] for i in items]


# The stubbed provider reply, modelled on what synthesis.SYSTEM_PROMPT actually asks for:
# "Ring 1 = adjacent: a natural next move" for directions that cite evidence, "Ring 2 =
# radical: contrarian, borrowed from another field, or a removed constraint" for the ones
# that cite none ("If nothing supports a direction, return an empty evidence_ids array").
# That correlation is the realistic case and it is the entire reason this round exists — it
# is what turns `ring` and `novelty_class` into an oracle on the live path.
#
# `slots` indexes into the ids the prompt offered. Deliberately NOT a 1:1 fan-out: one
# direction cites two cards, one card is cited twice, and one card is cited by nobody, so
# `evidence_ids` and its length vary among the sourced directions the way a real reply does.
#
# The order is deliberately MIXED rather than sourced-first. A status-sorted reply would
# make the array ORDER itself the disclosing channel (and would make the layout_orbit
# assertions pass or fail for a reason that has nothing to do with _wire_graph).
#
# `why_pursue` is supplied on some directions and left empty on others, on BOTH sides of the
# sourced/unsourced split. Rewritten for what shipped: an earlier version of this note said
# the empty ones make "synthesis._validate's WHY_PURSUE_FALLBACK fire on both sides", which
# described a fallback that no longer exists. synthesis.py:576-585 now discards the model's
# sentence unconditionally (`why_pursue = WHY_PURSUE`, with WHY_PURSUE_FALLBACK kept only as
# an alias whose own comment says "nothing falls back to it, everything is set to it"). So
# the mix here exercises both INPUTS to that discard — a model that wrote a sentence and a
# model that wrote nothing — and test 30(e2) asserts the shipped outcome: one constant on
# every direction whatever came back. The adversarial case, where the model's sentences name
# the status outright, is test 36.
_LIVE_REPLY_PLAN = (
    # (label, ring, novelty_class, rationale, why_pursue, slots)
    ("Federate agent workload identity instead of minting static keys", 1, "adjacent",
     "Attested short-lived identity is the mechanism the retrieved material describes.",
     "It changes what an attacker gets from a stolen credential.", (0,)),
    ("Treat every retrieved tool result as attacker-controlled input", 1, "adjacent",
     "Follows directly from how indirect injection reaches tool selection.",
     "", (1,)),
    ("Abolish the per-agent identity boundary and pool all capability", 2, "contrarian",
     "Inverts the separation the whole area assumes without arguing for it.",
     "If pooling is cheaper to reason about, the boundary is costing more than it buys.", ()),
    ("Borrow quorum signalling from insect colonies for agent consensus", 2, "surprising",
     "Imported wholesale from collective behaviour in biology.",
     "", ()),
    ("Chain audit records so a single edited entry is detectable", 1, "adjacent",
     "Combines the tamper-evidence and egress material into one control.",
     "", (0, 2)),
    ("Assume the audit log is already forged and design for that", 2, "contrarian",
     "Removes the assumption that the record can be trusted at all.",
     "", ()),
    ("Price allowlisted egress domains as potential covert channels", 1, "adjacent",
     "Extends the allowlist material with an explicit channel-capacity view.",
     "An allowlist that is never re-scored decays into an open channel.", (2,)),
    ("Run agents ten years forward where compute is effectively free", 2, "speculative",
     "Projects the constraint forward until it disappears.",
     "It separates the constraints that are structural from the ones that are temporary.", ()),
)


def _live_model_directions(ids: list[str], plan=None) -> list[dict]:
    """SCHEMA-shaped `directions`, cross-checked against synthesis.SCHEMA's own required
    list so a schema change cannot leave this stub quietly emitting the old shape.

    `plan` defaults to _LIVE_REPLY_PLAN. Test 36 passes an adversarial one instead; the seam
    exists so that there is exactly ONE live-path harness rather than a second copy that can
    drift away from the shipped chain this one drives.
    """
    required = synthesis.SCHEMA["properties"]["directions"]["items"]["required"]
    out = []
    for label, ring, novelty, rationale, why, slots in (plan or _LIVE_REPLY_PLAN):
        item = {"label": label, "ring": ring, "novelty_class": novelty,
                "rationale": rationale, "why_pursue": why,
                "evidence_ids": [ids[i] for i in slots], "plausibility": 0.7 if slots else 0.4}
        assert sorted(item) == sorted(required), (
            f"synthesis.SCHEMA now requires {sorted(required)}; this stub emits "
            f"{sorted(item)} and would no longer be modelling the shipped contract")
        out.append(item)
    return out


class _RecordingResearch:
    """Delegates to the seeded corpus and snapshots what RETRIEVAL produced, before any
    synthesis runs. orchestrator._build calls retrieve() then evidence() and only then
    synthesis.propose_directions, so these two snapshots are provably pre-synthesis — which
    is what makes "evidence[]/sources[] are retrieval-only" a checkable statement rather
    than a comparison of the wire against itself."""

    def __init__(self, inner):
        self.inner = inner
        self.sources = None
        self.evidence_cards = None

    def retrieve(self, query):
        out = self.inner.retrieve(query)
        self.sources = [to_dict(s) for s in out]
        return out

    def evidence(self):
        ev = self.inner.evidence()
        self.evidence_cards = [to_dict(c) for c in ev]
        return ev


def _live_path_graph(plan=None):
    """(graph, research recorder, transport record, orchestrator, session) off the real live
    chain. `plan` selects which stubbed model reply to serve; see _live_model_directions.

    No network: synthesis.urllib_post is swapped for the duration and restored in a finally,
    and RADICALGRAPH_NO_NETWORK stays set the whole time — if the swap ever failed to take,
    the real transport would raise SynthesisUnavailable("network_disabled") rather than dial
    out, propose_directions would return [] and the graph would silently fall back to the
    heuristic lenses. That silent fallback is why `record` is asserted so hard below.
    """
    record = {"calls": 0, "bodies": [], "offered": [], "error": None}

    def fake_post(url, headers, body, timeout):
        record["calls"] += 1
        record["bodies"].append(body)
        try:
            ids = _ids_offered_to_the_model(body)
            record["offered"] = list(ids)
            assert len(ids) >= 3, f"the corpus offered only {len(ids)} cards to cite"
            return {"status": "completed",
                    "steps": [{"type": "model_output",
                               "content": json.dumps(
                                   {"directions": _live_model_directions(ids, plan)})}],
                    "usage": {"total_input_tokens": 1234, "total_output_tokens": 2345}}
        except Exception as exc:                     # noqa: BLE001 — recorded, then re-raised
            record["error"] = f"{type(exc).__name__}: {exc}"
            raise

    research = _RecordingResearch(OfflineResearchProvider())
    real_post = synthesis.urllib_post
    synthesis.urllib_post = fake_post
    try:
        with _env(RESEARCH_PROVIDER="live", GEMINI_API_KEY=LIVE_API_KEY,
                  ANTHROPIC_API_KEY=None):
            assert config.provider_mode() == "live", (
                "config.provider_mode() is not 'live' under this env; the whole point of "
                "these tests is the mode the app ships in")
            assert config.synthesis_backend() == "gemini", \
                f"expected the gemini backend, got {config.synthesis_backend()!r}"
            orc = Orchestrator(research=research)
            s = orc.create_session(LIVE_PROMPT)
            orc.anchor(s.id)
            orc.approve_intent(s.id, approved=True)
            g = orc.expand(s.id)
    finally:
        synthesis.urllib_post = real_post
    assert record["error"] is None, (
        "the stubbed transport raised, so propose_directions swallowed it and the graph "
        f"fell back to the heuristic lenses: {record['error']}")
    assert record["calls"] == 1, (
        f"the synthesis transport was called {record['calls']} times, not once — the live "
        "path did not run exactly one synthesis for this expand")
    return g, research, record, orc, s


# 30 — the fixture itself, asserted before anything is concluded from it. Every later live
#      test is worthless if this graph is quietly the offline one, and the failure mode is
#      silent by construction: propose_directions returns [] for ANY problem and _build
#      falls straight through to the heuristic lenses. This also pins the leak the round was
#      convened for: on this graph the MODEL's (ring, novelty_class) pair is INJECTIVE into
#      NodeStatus — a full oracle — which is exactly what was on the wire before the fix.
def test_live_synthesis_path_really_runs_and_reproduces_the_ring_oracle():
    g, research, record, orc, _s = _live_path_graph()

    # (a) the request was built by the real GeminiSynthesizer, not by this test.
    body = record["bodies"][0]
    assert body["response_format"]["schema"] is synthesis.SCHEMA, \
        "the request did not carry synthesis.SCHEMA; _request was not the shipped one"
    assert synthesis.SYSTEM_PROMPT.split("\n")[0] in body["system_instruction"], \
        "the request did not carry synthesis.SYSTEM_PROMPT"
    assert body["model"] == synthesis.DEFAULT_GEMINI_MODEL, \
        f"unexpected model on the request: {body['model']!r}"

    # (b) the ids the stub cited really were the graph's own cards, i.e. _validate's
    #     allowlist filter passed them rather than dropping them as invented.
    card_ids = {c.id for c in g.evidence}
    assert record["offered"] and set(record["offered"]) <= card_ids, \
        f"the envelope offered ids that are not on the graph: {record['offered']}"
    cited = {eid for e in g.edges for eid in e.evidence_ids}
    assert cited, "no direction on the live graph cites any evidence; _validate dropped them all"
    assert cited <= card_ids, f"a direction cites an id that is not a graph card: {cited - card_ids}"
    assert card_ids - cited, (
        "every retrieved card is cited; the fixture no longer has an uncited card and the "
        "evidence[] checks lose their most interesting case")

    # (c) _LENSES was never consulted: no node label is a heuristic lens label.
    lens_labels = [row[0] for row in engines._LENSES]
    labels = [n.label for n in g.nodes if n.type != NodeType.CENTER]
    assert labels, "the live graph has no directions at all"
    for lab in labels:
        assert not any(lab.startswith(lens) for lens in lens_labels), (
            f"{lab!r} is a heuristic _LENSES label — this graph came from engines.py, not "
            "from synthesis.py, and every live-path assertion below would be a lie")
    assert {n.label for n in g.nodes if n.type != NodeType.CENTER} == \
           {p[0] for p in _LIVE_REPLY_PLAN}, \
        "the graph's directions are not the ones the stubbed model returned"

    # (d) the orchestrator recorded a synthesis, i.e. it took the live branch.
    actions = [e.get("user_action") for e in orc.store.audit.entries]
    assert "llm_synthesis" in actions, \
        f"no llm_synthesis audit entry; orchestrator._build took the offline branch: {actions}"

    # (e) BOTH statuses are present. A vacuous pass here is the failure mode this whole
    #     epic exists to correct, so it is asserted before any non-injectivity claim.
    others = [n for n in g.nodes if n.type != NodeType.CENTER]
    present = sorted({n.status.value for n in others})
    sourced = [n for n in others if n.status == NodeStatus.SOURCED]
    hypo = [n for n in others if n.status == NodeStatus.HYPOTHESIS]
    assert sourced, f"the live fixture produced no SOURCED direction; statuses: {present}"
    assert hypo, f"the live fixture produced no HYPOTHESIS direction; statuses: {present}"

    # (e2) ...and why_pursue is ONE constant across the whole split. Rewritten for what
    #      shipped: this used to assert that WHY_PURSUE_FALLBACK "lands on both sides",
    #      which described a fallback that fires on omission. synthesis.py:576-585 no longer
    #      has one — it discards the model's sentence for every direction and assigns
    #      WHY_PURSUE, and WHY_PURSUE_FALLBACK is now only an alias for that same literal.
    #      So the checkable claim is the stronger one: every direction, sourced or not,
    #      carries the identical Phase 0 constant, and the two modules agree on its text.
    #      Test 36 is the adversarial form — a model that writes the status out in words.
    edge_by_target = {e.target: e for e in g.edges}
    whys = {n.status.value: set() for n in others}
    for n in others:
        whys[n.status.value].add(edge_by_target[n.id].why_pursue)
    assert whys == {st: {synthesis.WHY_PURSUE} for st in whys}, (
        "why_pursue is not the single Phase 0 constant on every live-path direction — some "
        f"status carries different prose, which is a sourcedness channel: {whys}")
    assert synthesis.WHY_PURSUE == engines.WHY_PURSUE == synthesis.WHY_PURSUE_FALLBACK, (
        "the live path and the offline path no longer emit the same why_pursue literal "
        f"({synthesis.WHY_PURSUE!r} vs {engines.WHY_PURSUE!r}); which provider ran is then "
        "readable off the prose")
    # ...and the plan really did exercise both inputs to that discard, or the assertion
    # above would hold for a fixture in which the model never wrote a sentence at all.
    supplied = {bool(row[4]) for row in _LIVE_REPLY_PLAN}
    assert supplied == {True, False}, (
        "the live fixture no longer mixes present and absent why_pursue from the model; the "
        f"discard is then only tested on one input: {supplied}")

    # (f) THE LEAK. On this graph the model's own (ring, novelty_class) pair determines
    #     NodeStatus exactly — every pair maps to one status, no pair is shared. That is the
    #     property that made node.type an oracle, and it is why both fields had to leave the
    #     wire. If this ever stops holding, the live fixture has stopped modelling the
    #     correlation SYSTEM_PROMPT steers and test 31's ring mutation would prove nothing.
    pairs = {}
    for n in others:
        pairs.setdefault((n.ring, n.novelty_class.value if n.novelty_class else None),
                         set()).add(n.status.value)
    table = {str(k): sorted(v) for k, v in pairs.items()}
    ambiguous = [k for k, v in pairs.items() if len(v) > 1]
    assert not ambiguous, (
        "the live fixture no longer reproduces the ring oracle — some (ring, novelty_class) "
        f"pair now spans two statuses ({ambiguous}), so removing those fields from the wire "
        f"is no longer what this test proves: {table}")
    assert len(pairs) > 1, f"only one (ring, novelty_class) pair exists; nothing was partitioned: {table}"


# The one accepted channel, excluded by name and by nothing else. `evidence_ids` IS the
# provenance Phase 0 keeps, and its LENGTH is the accepted evidence-count residual. Not
# excluded, and deliberately: conflict_flag, rationale, why_pursue, layout_orbit, type,
# label, relationship, and every id.
ACCEPTED_CHANNEL = ("evidence_ids",)

_STATUS_TOKEN_RES = {s.value: re.compile(rf"\b{re.escape(s.value)}\b", re.I) for s in NodeStatus}
_NEEDS_REVIEW_PROSE_RE = re.compile(r"\bneeds[ _-]review\b", re.I)


def _frozen(value) -> str:
    """A stable, hashable rendering of any wire value, so dicts and lists bucket too."""
    return json.dumps(value, sort_keys=True, default=str)


def _status_token_signature(value) -> frozenset:
    """Which NodeStatus words appear in this value. Used only for keys whose values are
    per-direction unique: those define no grouping a client could read, so the remaining
    way they can disclose status is by saying it in words — which is precisely how
    `why_pursue` leaked before it stopped branching on bool(evidence_ids)."""
    text = _frozen(value)
    found = {name for name, rx in _STATUS_TOKEN_RES.items() if rx.search(text)}
    if _NEEDS_REVIEW_PROSE_RE.search(text):
        found.add(NodeStatus.NEEDS_REVIEW.value)
    return frozenset(found)


def _assert_no_wire_key_recovers_status(wire: dict, g, who: str) -> dict:
    """No key on a wire node or wire edge sorts the directions by internal NodeStatus.

    The keys are ENUMERATED off the payload, never listed here: a hardcoded field list is
    how five rounds of this epic each closed the leak they knew about and shipped the next
    one. Whatever `_wire_graph` emits gets checked, including fields added after this test
    was written.

    Per key, the rule is:
      1. If some value is shared by a SOURCED and a HYPOTHESIS direction, the key cannot
         separate them. Pass. (This is the non-injectivity requirement, and it is what
         `ring`, `novelty_class` and the old `type` all fail on a live-path graph.)
      2. Otherwise the key's values do separate the two. That is acceptable only if no
         value is shared by two directions at all — an id, or free text, which groups
         nothing and which a client cannot invert without already knowing the answer. Any
         REPEATED value at this point is a status-aligned partition: fail loudly.
      3. For those per-direction-unique keys, the residual disclosure route is the text
         itself, so their NodeStatus-word signature must also be non-injective.

    Free prose (label / rationale / why_pursue) stays an open channel that no field strip
    can close — rule 3 pins the pipeline's own contribution to it (the removed
    bool(evidence_ids) branch in synthesis._validate and engines.PossibilityEngine), not
    what a model may choose to write.

    Returns {"family.key": verdict} so a caller can print what was actually checked.
    """
    status_by_node = {n.id: n.status.value for n in g.nodes if n.type != NodeType.CENTER}
    present = sorted(set(status_by_node.values()))
    assert NodeStatus.SOURCED.value in present, \
        f"{who}: no SOURCED direction in this graph; statuses present: {present}. " \
        "Every assertion below would hold vacuously — fix the fixture, not the assertion."
    assert NodeStatus.HYPOTHESIS.value in present, \
        f"{who}: no HYPOTHESIS direction in this graph; statuses present: {present}. " \
        "Every assertion below would hold vacuously — fix the fixture, not the assertion."

    wire_nodes = {n["id"]: n for n in wire["nodes"]}
    assert set(wire_nodes) == {n.id for n in g.nodes}, \
        f"{who}: wire nodes do not correspond 1:1 to model nodes; the pairing is unsound"
    edges_by_target = {}
    for e in wire["edges"]:
        edges_by_target.setdefault(e["target"], []).append(e)

    families = {"node": {}, "edge": {}}
    for nid in status_by_node:
        families["node"][nid] = wire_nodes[nid]
        es = edges_by_target.get(nid) or []
        assert len(es) == 1, \
            f"{who}: direction {nid} has {len(es)} wire edges; the node/edge pairing is unsound"
        families["edge"][nid] = es[0]

    report = {}
    for family, items in families.items():
        keysets = {frozenset(item) for item in items.values()}
        assert len(keysets) == 1, (
            f"{who}: not every wire {family} carries the same keys. Key PRESENCE is itself a "
            f"channel — an optional field is readable as a status flag: "
            f"{[sorted(k) for k in keysets]}")
        for key in sorted(next(iter(keysets))):
            label = f"{family}.{key}"
            if key in ACCEPTED_CHANNEL:
                report[label] = "excluded — accepted channel (evidence_ids and its length)"
                continue
            buckets, holders = {}, {}
            for nid, item in items.items():
                v = _frozen(item[key])
                buckets.setdefault(v, set()).add(status_by_node[nid])
                holders.setdefault(v, []).append(nid)
            table = {v[:90]: sorted(s) for v, s in buckets.items()}
            if any({NodeStatus.SOURCED.value, NodeStatus.HYPOTHESIS.value} <= s
                   for s in buckets.values()):
                report[label] = "non-injective — some value spans both statuses"
                continue
            repeated = sorted(v[:90] for v, ns in holders.items() if len(ns) > 1)
            assert not repeated, (
                f"{who}: wire {label} partitions the directions by NodeStatus. Every value it "
                f"repeats is held only by directions of one status, so a client reads "
                f"sourcedness straight off it — that is what `ring` did. Repeated values: "
                f"{repeated}\n  value -> statuses: {table}")
            sig = {}
            for nid, item in items.items():
                sig.setdefault(_status_token_signature(item[key]), set()).add(status_by_node[nid])
            sig_table = {tuple(sorted(k)): sorted(v) for k, v in sig.items()}
            assert any({NodeStatus.SOURCED.value, NodeStatus.HYPOTHESIS.value} <= s
                       for s in sig.values()), (
                f"{who}: wire {label} is per-direction unique, but the NodeStatus words it "
                f"contains still split the directions by status — the value says in prose "
                f"what the field strip removed: {sig_table}")
            report[label] = "per-direction unique; its NodeStatus-word signature is non-injective"
    assert report, f"{who}: no keys were checked at all"
    return report


def _assert_corpus_collections_are_retrieval_only(wire, research, who) -> dict:
    """evidence[] and sources[] carry nothing produced after retrieval.

    Why this and not the value -> status non-injectivity rule the nodes and edges get: a
    card is attributed to a direction only by being CITED, and a direction that cites is
    SOURCED or NEEDS_REVIEW by construction (engines.py: `sourced = bool(c.evidence_ids)`).
    So no card-level value can ever be shared by a sourced and a hypothesis direction, and
    "assert non-injectivity here" would be asserting that `evidence_ids` — the accepted
    channel — does not exist. Unsatisfiable, therefore not the property.

    The checkable property is stronger anyway: every key on every wire card and wire source
    is compared against the snapshot _RecordingResearch took when retrieval returned, before
    synthesis ran at all. No key may be added and no value may change, with one documented
    exception — the fixture-URL redaction, which must be exactly engines._render_source of
    the retrieved URL. Nothing derived from a NodeStatus, an evidence_ids choice or a model
    reply can survive that comparison, whatever its name.
    """
    before = {"evidence": research.evidence_cards, "sources": research.sources}
    assert before["evidence"], f"{who}: retrieval produced no evidence cards; nothing to check"
    assert before["sources"], f"{who}: retrieval produced no sources; nothing to check"
    report = {}
    for family in ("evidence", "sources"):
        recorded = {item["id"]: item for item in before[family]}
        items = wire.get(family)
        assert items, f"{who}: the wire carried no {family}[]; this check would be vacuous"
        assert {i["id"] for i in items} == set(recorded), \
            f"{who}: wire {family}[] ids do not match what retrieval produced"
        keysets = {frozenset(i) for i in items}
        assert len(keysets) == 1, (
            f"{who}: not every wire {family} entry carries the same keys — key presence is a "
            f"channel: {[sorted(k) for k in keysets]}")
        for item in items:
            rec = recorded[item["id"]]
            for key, value in item.items():
                assert key in rec, (
                    f"{who}: wire {family}.{key} = {value!r} did not come from retrieval. It "
                    "was added after the corpus was fetched, which is the only way a "
                    "status-derived value can reach this collection.")
                want = rec[key]
                if family == "sources" and key == "url" and want:
                    # The one documented transform: providers.py seeds an example.org demo
                    # corpus and handing those out as citations is fabricated provenance.
                    want = engines._render_source(want)
                assert value == want, (
                    f"{who}: wire {family}.{key} was rewritten between retrieval and the "
                    f"wire: {value!r} != {want!r}")
            for banned in BANNED_ANYWHERE:
                assert banned not in item, \
                    f"{who}: wire {family} entry still carries {banned!r} = {item[banned]!r}"
        report[family] = f"{len(items)} entries, keys {sorted(next(iter(keysets)))}"
    return report


# 31 — THE TEST THIS ROUND WAS CONVENED FOR. Same graph the app builds in production, built
#      without a socket or a key, run through the shipped `_wire_graph` body. Every key that
#      is actually present on a node and on an edge is enumerated off the payload and asked
#      whether it recovers NodeStatus. `ring` and `novelty_class` are not named anywhere in
#      the check: if they came back they would be caught as two more keys that partition the
#      directions perfectly, and so would whatever replaces them next.
def test_live_synthesis_wire_has_no_surviving_status_oracle():
    g, research, record, orc, _s = _live_path_graph()
    wire = _real_wire_graph()(g)
    report = _assert_no_wire_key_recovers_status(wire, g, "live-path api._wire_graph")
    # The two fields this round removed must be absent by NAME as well, everywhere in the
    # payload — the enumeration above would pass a `ring` that had been renamed, but it
    # would also pass a `ring` that had been made harmless, and the shipped decision was
    # removal. Belt and braces, on the whole serialized body.
    whole = json.dumps(wire)
    for gone in ("ring", "novelty_class"):
        assert f'"{gone}"' not in whole, \
            f"the live-path wire carries a {gone!r} key: {whole[:400]}"
    # ...and the UI fields still arrive, so the strip did not simply gut the payload.
    _assert_wire_body(wire, "live-path api._wire_graph")
    checked = sorted(k for k in report if k.startswith(("node.", "edge.")))
    assert len(checked) >= 10, \
        f"only {len(checked)} node/edge keys were enumerated; the payload looks truncated: {checked}"
    print("      live-path keys checked: " + "; ".join(f"{k}: {report[k]}" for k in checked))


# 32 — the same live graph, on the two collections a per-item key check structurally cannot
#      cover. See _assert_corpus_collections_are_retrieval_only for why non-injectivity is
#      the wrong (indeed unsatisfiable) property here and what replaces it.
def test_live_synthesis_wire_evidence_and_sources_carry_only_retrieval_values():
    g, research, record, orc, _s = _live_path_graph()
    wire = _real_wire_graph()(g)
    # Non-vacuity: the corpus really does carry the banned scalars BEFORE the strip, so a
    # clean wire is the strip's doing and not a statement about providers.py.
    assert any(c.get("confidence") for c in research.evidence_cards), \
        "no retrieved card carried a confidence value; nothing was there to leak"
    assert any(s.get("quality_score") for s in research.sources), \
        "no retrieved source carried a quality_score; nothing was there to leak"
    assert all(s.get("trust_tag") for s in research.sources), \
        "no retrieved source carried a trust_tag; nothing was there to leak"
    report = _assert_corpus_collections_are_retrieval_only(
        wire, research, "live-path api._wire_graph")
    print("      live-path corpus checked: " + "; ".join(f"{k}: {v}" for k, v in report.items()))


# 33 — the OFFLINE equivalent, kept rather than replaced. Both modes ship: a fresh clone
#      with no keys runs the heuristic lenses, and the deployed app runs synthesis. The
#      previous rounds guarded only this path and that is exactly how `ring` survived them,
#      but deleting it now would leave the fixture path unguarded for the same reason.
#      Identical rules, same enumeration, different producer of the candidates.
def test_offline_wire_has_no_surviving_status_oracle():
    research = _RecordingResearch(OfflineResearchProvider())
    orc = Orchestrator(research=research)
    assert config.provider_mode() != "live", (
        "the test environment is in live mode; conftest.py/run_tests.py are supposed to "
        "delete RESEARCH_PROVIDER and the keys, and this test must run the fixture path")
    s = orc.create_session(LIVE_PROMPT)
    orc.anchor(s.id)
    orc.approve_intent(s.id, approved=True)
    g = orc.expand(s.id)
    assert "llm_synthesis" not in [e.get("user_action") for e in orc.store.audit.entries], \
        "the offline path ran a synthesis; this test is no longer guarding the fixture path"
    wire = _real_wire_graph()(g)
    report = _assert_no_wire_key_recovers_status(wire, g, "offline-path api._wire_graph")
    whole = json.dumps(wire)
    for gone in ("ring", "novelty_class"):
        assert f'"{gone}"' not in whole, \
            f"the offline-path wire carries a {gone!r} key: {whole[:400]}"
    _assert_wire_body(wire, "offline-path api._wire_graph")
    _assert_corpus_collections_are_retrieval_only(
        wire, research, "offline-path api._wire_graph")
    checked = sorted(k for k in report if k.startswith(("node.", "edge.")))
    print("      offline-path keys checked: " + "; ".join(f"{k}: {report[k]}" for k in checked))


# ---------------------------------------------------------------------------
# The Final round (tests 34-36).
#
# The recurring defect in this epic was never any individual leak: it was that every guard
# was scoped to a hardcoded field list, one file, or one provider path, so the NEXT leak
# walked past it. Round 6 demonstrated it on itself — reinstating the leaked bit under a new
# field name left both the field-name lists and the offline prose test green.
#
# These three guard the class:
#   34  the set of graph fields a page may read is DERIVED from the wire, not listed here.
#   35  the drawing's inputs, asserted on the layout expressions the pages actually contain.
#   36  the why_pursue guard on the LIVE path, against a stub that tries to leak through it.
# ---------------------------------------------------------------------------

def _page_script(path: pathlib.Path) -> str:
    """The <script> text of an index.html with WHOLE-LINE `//` comments removed.

    Only lines whose stripped form STARTS with `//` are dropped. That cannot delete
    executable code — such a line is a comment in its entirety — and it leaves trailing
    comments in, so the scans built on this are over- rather than under-inclusive. A block
    comment or an HTML comment inside the script would break that reasoning, so both are
    asserted absent rather than assumed; neither page has any today.

    Comment removal matters here only because prose contains property-shaped noise: "i.e.
    the" parses as a read of `.the` on a receiver called `e`. The BAN in test 8(e) does not
    use this helper — it runs on the raw file, where over-catching a comment is harmless.
    """
    src = path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", src, re.S)
    assert scripts, f"{path.name} has no <script> block; this scan can no longer see the page"
    js = "\n".join(scripts)
    assert "/*" not in js, (
        f"{path.name} now uses a /* */ comment inside <script>; the whole-line stripper "
        "below cannot see it and would leave prose in the scan")
    assert "<!--" not in js, (
        f"{path.name} now uses an HTML comment inside <script>; same problem")
    return "\n".join(ln for ln in js.splitlines() if not ln.strip().startswith("//"))


def _object_literal_keys(script: str, collection: str) -> set:
    """Top-level keys of every object literal pushed into `nodes` / `edges` client-side.

    Reads alone are not the whole channel. The repo-root demo BUILDS its own graph, and the
    two fields the Live round removed from it had sat in client state unrendered — "one
    template literal from becoming a visible grade", in that page's own words. A field
    written into a node here but never read would pass a read-only scan, so the keys are
    bounded by the same wire contract the reads are.

    Matches `nodes.push({...})` and `nodes=[{...}]` (and the edge equivalents), brace-matched
    rather than regexed to the closing `}` so a nested object cannot truncate the span.
    """
    keys = set()
    for m in re.finditer(rf"\b{collection}\s*(?:\.push\(|=\s*\[)\s*\{{", script):
        depth, i = 1, m.end()
        while i < len(script) and depth:
            depth += {"{": 1, "}": -1}.get(script[i], 0)
            i += 1
        body, d2 = script[m.end():i - 1], 0
        for k in re.finditer(r"[{\[(]|[}\])]|([A-Za-z_$][\w$]*)\s*:", body):
            if k.group(1) is not None:
                if d2 == 0:
                    keys.add(k.group(1))
            else:
                d2 += 1 if k.group(0) in "{[(" else -1
    return keys


def _graph_property_reads(script: str) -> dict:
    """{"node": {prop, ...}, "edge": {prop, ...}} — every graph field the page touches.

    Both pages bind a graph node to `n` and a graph edge to `e` throughout — that is the
    convention test_ui_wire_field_list_is_grounded_in_the_frontend already depends on, and
    _wire_field_read_sites below asserts the loops that produce those bindings still do.
    Both names are also reused by two DOM helpers (`clear(n)` and `el(tag,cls,text)`), which
    is why PAGE_LOCAL_PROPS carries the four DOM property names with a reason each rather
    than the scan trying to tell the two apart.

    Object-literal keys are unioned in so a field WRITTEN into client node/edge state counts
    as touching it even if nothing reads it back yet.
    """
    return {"node": set(re.findall(r"\bn\s*\??\.\s*([A-Za-z_$][\w$]*)", script))
                    | _object_literal_keys(script, "nodes"),
            "edge": set(re.findall(r"\be\s*\??\.\s*([A-Za-z_$][\w$]*)", script))
                    | _object_literal_keys(script, "edges")}


# Properties that exist only in the browser, with the reason each is not a channel. Anything
# NOT here has to be a key api._wire_graph actually emits.
PAGE_LOCAL_PROPS = {
    "node": {
        "_x": "layout coordinate computed inside draw() from the radius selector; not sent",
        "_y": "layout coordinate computed inside draw() from the radius selector; not sent",
        "isCenter": ("repo-root demo only. A structural anchor flag standing in for the "
                     "wire's `type`, set literally `true` on the one centre node and absent "
                     "elsewhere, so it cannot carry a per-direction bit"),
        "firstChild": "DOM: the clear(node) helper binds an ELEMENT, not a graph node, to `n`",
        "removeChild": "DOM: the clear(node) helper binds an ELEMENT, not a graph node, to `n`",
    },
    "edge": {
        "className": "DOM: the el(tag,cls,text) helper binds an ELEMENT to `e`",
        "textContent": "DOM: the el(tag,cls,text) helper binds an ELEMENT to `e`",
    },
}
# Non-vacuity: the scan must still be finding the reads we know are there. Without this, a
# regex that stopped matching would report an empty set and pass every subset check below.
MUST_STILL_READ = {"node": {"label", "layout_orbit"},
                   "edge": {"evidence_ids", "rationale", "why_pursue", "target"}}


def _wire_key_sets(orc):
    """(node keys, edge keys, retired names) computed from a REAL graph through the shipped
    _wire_graph body. `retired` is every property models.py serializes that the wire does not
    send — derived, so it updates itself when a field is added or removed. That is the whole
    point: the previous page guards hardcoded which names to look for, and the next leak was
    always a name that was not on the list."""
    s, g, p, _ = _full_path(orc)
    wire, raw = _real_wire_graph()(g), to_dict(g)
    keys = {}
    for family in ("nodes", "edges", "evidence", "sources"):
        assert wire.get(family) and raw.get(family), \
            f"the graph carried no {family}; every derivation below would be vacuous"
        keys[family] = (set().union(*(set(i) for i in wire[family])),
                        set().union(*(set(i) for i in raw[family])))
    retired = set().union(*(m for _, m in keys.values())) - \
        set().union(*(w for w, _ in keys.values()))
    return keys["nodes"][0], keys["edges"][0], retired


# 34 — THE CLASS-LEVEL PAGE GUARD. Test 8 bans the retired fields BY NAME; this one never
#      names a field. It asks what api._wire_graph actually sends, and requires every graph
#      property either page reads to be in that set. `ring` under a new name fails here for
#      the same reason `ring` did: the wire does not send it.
def test_no_index_html_reads_a_graph_field_the_wire_does_not_send(orc):
    node_keys, edge_keys, retired = _wire_key_sets(orc)
    # Non-vacuity, twice over. If the model stopped carrying the retired fields, `retired`
    # would empty out and "no page reads a retired field" would be a statement about
    # models.py rather than about the pages.
    assert {"ring", "novelty_class", "status", "confidence"} <= retired, (
        "models.py no longer carries all four fields Phase 0 retired from the wire "
        f"(derived retired set: {sorted(retired)}); this guard would stop proving they are "
        "absent from the pages")
    assert set(RETIRED_BY_NAME) <= retired, (
        f"RETIRED_BY_NAME names {sorted(set(RETIRED_BY_NAME) - retired)} which the wire now "
        "sends, or models.py no longer carries; test 8(e) and this test disagree")
    assert "layout_orbit" in node_keys and "layout_orbit" not in retired, \
        "layout_orbit is not a server-emitted wire field any more; the pages read it"

    pages = _repo_index_htmls()
    assert len(pages) >= 2, f"the walk found {len(pages)} pages; both demos must be in scope"
    seen_any = {"node": set(), "edge": set()}
    for p in pages:
        who = p.relative_to(REPO_ROOT)
        reads = _graph_property_reads(_page_script(p))
        for family, allowed_wire in (("node", node_keys), ("edge", edge_keys)):
            got = reads[family]
            seen_any[family] |= got
            allowed = allowed_wire | set(PAGE_LOCAL_PROPS[family])
            extra = sorted(got - allowed)
            # The offending field is reported BEFORE the non-vacuity tripwire, so a mutation
            # that both introduces a field and removes layout_orbit names the new field
            # rather than only complaining that layout_orbit went missing. The tripwire still
            # runs, and still catches a scan that has stopped matching anything.
            assert not extra, (
                f"{who} reads {family} propert{'y' if len(extra) == 1 else 'ies'} {extra}, "
                f"which api._wire_graph does not send and PAGE_LOCAL_PROPS does not "
                f"document. Either the wire quietly grew a field (in which case test 31/33 "
                f"has to prove it is not a status oracle first) or the page is reading "
                f"something the server retired. Wire sends: {sorted(allowed_wire)}")
            assert not (got & retired), (
                f"{who} reads retired {family} field(s) {sorted(got & retired)}")
            assert MUST_STILL_READ[family] <= got, (
                f"{who}: the {family} scan no longer finds "
                f"{sorted(MUST_STILL_READ[family] - got)}. The page changed shape or the "
                f"regex stopped matching; either way this check has silently stopped "
                f"guarding anything. Found: {sorted(got)}")
    # ...and the two pages together must have exercised the check on real fields, so a run
    # in which every page had been emptied out cannot report success.
    assert MUST_STILL_READ["node"] <= seen_any["node"] and \
           MUST_STILL_READ["edge"] <= seen_any["edge"], \
        f"no page read the fields this guard exists to bound: {seen_any}"


# The attributes and style properties that put a shape on screen. Not exhaustive of SVG, and
# it does not need to be: test 34 already bounds the WHOLE set of node/edge properties either
# page reads, so nothing outside that set can reach any sink, named here or not.
VISUAL_SINK_RE = re.compile(
    r"\.setAttribute\(\s*([\"'`])(r|cx|cy|x|y|x1|y1|x2|y2|d|fill|stroke|opacity|width|height|"
    r"stroke-width|stroke-opacity|fill-opacity|stop-color|offset|filter|viewBox)\1\s*,\s*(.*?)\)\s*;")
STYLE_SINK_RE = re.compile(r"\.style\.([A-Za-z]+)\s*=\s*([^;\n]+)")
# `<var> = <recv>.layout_orbit === <n> ? <a> : <b>` — the two-band radius selector, the one
# expression in either page that turns a node property into a drawn distance.
RADIUS_SELECTOR_RE = re.compile(
    r"([A-Za-z_$][\w$]*)\s*=\s*([A-Za-z_$][\w$]*)\s*\??\.\s*layout_orbit\s*={2,3}\s*\d+\s*\?"
    r"([^;\n]*)")


# 35 — THE RENDERED PICTURE, pinned at the only level Python can honestly pin it.
#
#      Stated plainly, because an overstating comment is itself a defect in this epic: this
#      test does NOT render anything and cannot prove what a browser draws. Proving that is
#      the jsdom suite's job (app/frontend/tests drives layout_orbit through the real page).
#      What this pins is the SOURCE invariant behind the drawing, which is what rounds 5-7
#      each got wrong and what no jsdom probe was run against until a human ran one by hand:
#        (a) each page contains exactly one radius selector, its discriminant is
#            `layout_orbit`, it reads no other property, and its result really does feed the
#            drawn coordinates;
#        (b) no expression assigned to a drawn attribute or style property reads a retired
#            field;
#        (c) colour/size/opacity are covered transitively rather than by naming them: test 34
#            bounds the complete set of node and edge properties either page reads, so a
#            visual quantity cannot be computed from a field outside that set. A weaker,
#            regex-per-visual-property version of (c) was considered and rejected — it would
#            look like coverage while missing `colorFor(n)`, which is how both pages actually
#            pick a fill.
def test_no_index_html_computes_a_drawn_property_from_a_retired_field(orc):
    _, _, retired = _wire_key_sets(orc)
    assert retired, "the derived retired set is empty; this test would hold vacuously"
    pages = _repo_index_htmls()
    for p in pages:
        who, script = p.relative_to(REPO_ROOT), _page_script(p)

        # (a) the radius selector
        sels = list(RADIUS_SELECTOR_RE.finditer(script))
        assert len(sels) == 1, (
            f"{who} has {len(sels)} layout_orbit radius selectors, not 1 — the drawing's "
            f"one evidence-blind band rule has been duplicated or replaced: "
            f"{[m.group(0) for m in sels]}")
        m = sels[0]
        var, recv, expr = m.group(1), m.group(2), m.group(0)
        props = {q for _, q in re.findall(
            r"\b([A-Za-z_$][\w$]*)\s*\??\.\s*([A-Za-z_$][\w$]*)", expr)}
        assert props == {"layout_orbit"}, (
            f"{who}'s radius selector reads {sorted(props)}, not just layout_orbit — the "
            f"drawn distance now depends on another field: {expr!r}")
        # ...and it is genuinely the radius: the variable it binds is what the drawn x/y
        # coordinates are computed from. Without this the selector could be dead code.
        for coord in ("_x", "_y"):
            assert re.search(rf"\{coord}\s*=[^;\n]*\b{re.escape(var)}\b", script), (
                f"{who}: the layout_orbit selector binds {var!r} but {coord} is not computed "
                f"from it, so this test is pinning an expression that draws nothing")
        assert re.search(rf"\b{re.escape(recv)}\.\s*_x\b", script), \
            f"{who}: {recv!r} is not the node receiver the drawing positions"

        # (b) every drawn attribute / style expression
        sinks = [(a, e) for _, a, e in VISUAL_SINK_RE.findall(script)]
        sinks += [("style." + a, e) for a, e in STYLE_SINK_RE.findall(script)]
        assert len(sinks) >= 10, (
            f"{who}: only {len(sinks)} visual sinks found; the extraction has stopped seeing "
            "the drawing code and this half proves nothing")
        for attr, e in sinks:
            for name in sorted(retired) + list(RETIRED_BY_NAME):
                assert not re.search(rf"(?<![\w$]){name}\b", e), (
                    f"{who} computes the drawn {attr!r} from the retired field {name!r}: "
                    f"{e.strip()[:160]}")


# The same eight directions as _LIVE_REPLY_PLAN, but every `why_pursue` is a sentence that
# states the direction's own status outright — the failure the round-2 fix was for, made as
# blatant as a model can make it. `rationale` is left status-neutral ON PURPOSE and that is
# not an oversight: synthesis.py:576-585 says in the file that rationale is NOT collapsed
# ("the only thing standing between it and the same leak is a SYSTEM_PROMPT instruction,
# which is a mitigation a model can ignore"). Putting the leak in rationale here would test
# a property the pipeline does not claim and would turn test 31's rule 3 red for a reason
# that has nothing to do with this guard. The accepted residual is recorded, not hidden.
_STATUS_REVEALING_PLAN = tuple(
    (label, ring, novelty, rationale,
     ("SOURCED — the retrieved sources back this direction directly; it is evidence-backed "
      "rather than a hypothesis, so it can be relied on.") if slots else
     ("HYPOTHESIS only — no evidence card supports this direction, it is unsourced and "
      "needs review before anyone relies on it."),
     slots)
    for label, ring, novelty, rationale, _why, slots in _LIVE_REPLY_PLAN)


# 36 — THE LIVE-PATH PROSE GUARD. Test 9 asserts why_pursue is one constant, and runs the
#      OFFLINE fixture path only — the exact scoping that let `ring` survive five rounds.
#      This drives the real synthesis chain through the documented `post_fn` seam (the same
#      _live_path_graph harness tests 30-32 use, parameterised rather than copied) with a
#      model that writes the status into every why_pursue it returns, and asserts the shipped
#      pipeline throws all of it away — on the model objects, on the wire, and in the six
#      rendered artifacts.
def test_live_path_why_pursue_is_the_phase_0_constant_whatever_the_model_writes():
    # The stub has to be adversarial or this proves nothing, so that is asserted before the
    # pipeline runs rather than assumed from the literals above.
    by_side = {"sourced": {row[4] for row in _STATUS_REVEALING_PLAN if row[5]},
               "unsourced": {row[4] for row in _STATUS_REVEALING_PLAN if not row[5]}}
    assert len(by_side["sourced"]) == 1 and len(by_side["unsourced"]) == 1, \
        f"the adversarial plan is not two distinct sentences: {by_side}"
    sourced_prose, hypo_prose = by_side["sourced"].pop(), by_side["unsourced"].pop()
    assert sourced_prose != hypo_prose, "both sides of the adversarial plan say the same thing"
    # ...and each one names its own status in words, measured with the same signature
    # function test 31 uses rather than by eye.
    assert NodeStatus.SOURCED.value in _status_token_signature(sourced_prose), \
        f"the sourced sentence does not actually disclose sourcedness: {sourced_prose!r}"
    assert NodeStatus.HYPOTHESIS.value in _status_token_signature(hypo_prose), \
        f"the unsourced sentence does not actually disclose hypothesis status: {hypo_prose!r}"
    assert synthesis.WHY_PURSUE not in (sourced_prose, hypo_prose), \
        "the adversarial plan already returns the Phase 0 constant; nothing would be discarded"

    g, research, record, orc, s = _live_path_graph(_STATUS_REVEALING_PLAN)

    # The stub really was consulted, and it really did send those sentences.
    sent = json.dumps(record["bodies"])          # the request, not the reply
    assert record["calls"] == 1 and record["error"] is None, \
        f"the live chain did not run cleanly: {record['calls']} calls, error {record['error']}"
    others = [n for n in g.nodes if n.type != NodeType.CENTER]
    present = sorted({n.status.value for n in others})
    assert NodeStatus.SOURCED.value in present and NodeStatus.HYPOTHESIS.value in present, \
        f"the adversarial fixture produced only {present}; there is no split to leak across"

    # (1) the model objects: one constant, on every direction, both statuses.
    whys = {e.why_pursue for e in g.edges}
    assert whys == {synthesis.WHY_PURSUE}, (
        "the live path kept the MODEL's why_pursue instead of the Phase 0 constant, so a "
        f"direction's sourcedness is readable straight off its prose: {sorted(whys)}")

    # (2) the wire: neither adversarial sentence survives anywhere in the payload, and no
    #     fragment of them either — a truncation or a re-wrap would still disclose.
    wire = _real_wire_graph()(g)
    whole = json.dumps(wire)
    for prose, side in ((sourced_prose, "sourced"), (hypo_prose, "unsourced")):
        assert prose not in whole, f"the {side} sentence crosses the wire verbatim"
        for fragment in ("evidence-backed", "no evidence card supports",
                         "HYPOTHESIS only", "SOURCED —"):
            assert fragment not in whole, \
                f"a fragment of the model's status prose survives on the wire: {fragment!r}"
    # ...and the whole-wire oracle check still holds on this graph, i.e. discarding the
    # sentence did not just move the bit somewhere else.
    _assert_no_wire_key_recovers_status(wire, g, "live-path (adversarial why_pursue)")

    # (3) the RENDERED artifacts — the surface test 9 guards, now on the live path. Every
    #     why_pursue sink across all six renderers, over a path holding every direction.
    center = [n for n in g.nodes if n.type == NodeType.CENTER][0]
    p = orc.save_path(g.id, [center.id] + [n.id for n in others])
    seen = set()
    for at in ArtifactType:
        art = orc.export(s.id, p.id, at, approved=at.value in APPROVAL_NEEDED,
                         acknowledge_clarifications=True)
        seen |= _rendered_why_pursue(art.content)
        for prose in (sourced_prose, hypo_prose):
            assert prose not in art.content, \
                f"{at.value} renders the model's status-revealing why_pursue verbatim"
    assert seen == {engines.WHY_PURSUE}, (
        "the live-path exports render more than one why_pursue sentence, so the rendered "
        f"prose still branches on evidence: {sorted(seen)}")
    assert engines.WHY_PURSUE == synthesis.WHY_PURSUE, \
        "the offline and live constants have diverged; which provider ran is readable"
