// Boots app/frontend/index.html inside jsdom with only the NETWORK layer stubbed, so the
// tests drive the page's real analyze/approveExpand/draw/select/doPursue/doPrune code.
// Nothing in here reimplements page logic; if it did, the suite would be testing itself.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { JSDOM, VirtualConsole } from "jsdom";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const INDEX_HTML = path.resolve(HERE, "..", "index.html");
const HTML = fs.readFileSync(INDEX_HTML, "utf8");

const res = (status, obj) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => obj,
  text: async () => JSON.stringify(obj),
  blob: async () => ({ size: 0, type: "application/json" }),
});

// Default fixtures. Every field a model controls can be overridden with a payload.
//
// SHAPE IS THE POINT. A fixture that does not match the shipped wire tests a page that
// does not exist, so every key below was read off api._wire_graph (and the dataclasses in
// models.py that to_dict serializes) rather than remembered:
//
//   graph    id, session_id, version, parent_graph_id, created_at, nodes, edges,
//            evidence, sources.  The graph's own id is keyed `id`, NOT `graph_id` — that
//            is what _wire_graph emits (models.Graph.id through to_dict) and what
//            contracts/api.md documents. `graph_id` is a key of the SSE `done` event and
//            of the pursue response, neither of which this client reads. An earlier
//            version of this fixture said `graph_id`, which is why the suite stayed green
//            while savePath() posted to /graphs/undefined/paths against the real backend.
//   node     {id, label, type, layout_orbit}. `ring`, `novelty_class`, `status` and
//            `confidence` are POPPED by _wire_graph (Phase 0 evidence-leak strip) and no
//            longer exist on the wire; `type` is collapsed to exactly "center" for the
//            centre and "direction" for everything else — "possibility", which this
//            fixture used to send, is not a value any backend can produce. `layout_orbit`
//            is ADDED server-side: 0 for the centre, else 1 + (k % 2) over the non-centre
//            nodes in array order. With one direction that is 1.
//   edge     {id, source, target, relationship, rationale, why_pursue, evidence_ids,
//            conflict_flag}; `confidence` is popped. `relationship` is a Relationship
//            value and engines.py emits EXPANDS for every synthesized edge.
//   evidence {id, source_id, summary, claim_type, supports}; `confidence` is popped.
//            `claim_type` is a ClaimType value — "fact" here, not a made-up string.
//   source   {id, title, url, origin, injection_flag}; `quality_score` and `trust_tag`
//            are popped, and `url` is passed through engines._render_source, which
//            replaces an example.org host with the literal engines.FIXTURE_SOURCE_TEXT.
//            The default below is therefore a NON-fixture url: that is what actually
//            survives the wire. See SOURCE_URLS for the other two shipped states.
export function makeGraph(f = {}) {
  const nid = f.nodeId ?? "n-1";
  return {
    id: f.graphId ?? "g-1",
    session_id: "sess-1",
    version: 1,
    parent_graph_id: null,
    created_at: "2026-01-01T00:00:00Z",
    nodes: [
      { id: "center", label: "Center topic", type: "center", layout_orbit: 0 },
      { id: nid, label: f.label ?? "Benign direction", type: "direction",
        layout_orbit: "layoutOrbit" in f ? f.layoutOrbit : 1 },
    ],
    edges: [{ id: "e-1", source: "center", target: nid, relationship: "expands",
      rationale: f.rationale ?? "benign rationale",
      why_pursue: f.whyPursue ?? "benign why pursue", evidence_ids: ["ev-1"],
      conflict_flag: false }],
    evidence: [{ id: "ev-1", source_id: "src-1", claim_type: f.claimType ?? "fact",
      summary: f.summary ?? "benign evidence summary", supports: "benign-topic" }],
    sources: [{ id: "src-1", title: f.sourceTitle ?? "Benign source title",
      url: "sourceUrl" in f ? f.sourceUrl : SOURCE_URLS.real, origin: "web",
      injection_flag: false }],
  };
}

// The three states source.url can be in by the time it reaches the browser.
// `real` passes engines._render_source byte-for-byte; `redacted` is what an example.org
// fixture is rewritten to server-side (not a URL, so index.html's `new URL()` throws and
// its client-side note never renders); `clientFixture` is an example.COM host, which the
// backend does NOT redact (engines._FIXTURE_HOST is "example.org" only) but index.html's
// own FIXTURE_HOST regex DOES match (it also covers .com and .net) — i.e. the class of url
// that still reaches the "↳ seeded demo fixture" row on the shipped stack.
export const SOURCE_URLS = {
  real: "https://arxiv.org/abs/2401.00001",
  redacted: "seeded demo fixture — not a real source",
  clientFixture: "https://example.com/seeded",
};
export function makeIntent(f = {}) {
  return { summary: f.intentSummary ?? "benign anchored intent",
    keywords: [f.intentKeyword ?? "benign-keyword", "second-keyword"],
    clarifying_question: f.clarify ?? "" };
}

function makeFetch(state) {
  return async (url, opts = {}) => {
    const u = String(url);
    const method = (opts.method || "GET").toUpperCase();
    state.calls.push({ url: u, method });
    if (u === "/config") return res(200, { effective_mode: "offline", synthesis: "none" });
    if (u === "/sessions" && method === "POST") return res(200, { session_id: "sess-1" });
    if (/^\/sessions\/[^/]+\/anchor$/.test(u)) return res(200, state.intent);
    if (/^\/sessions\/[^/]+\/expand$/.test(u)) return res(200, state.graph);
    if (u.includes("/pursue/") || u.includes("/prune/")) return res(200, state.graph);
    if (/\/undo$/.test(u)) return res(200, state.graph);
    // Routed on the graph id in the path, exactly like api.save_path: an id the store does
    // not hold is 404 graph_not_found, not a silent 201. A stub that answered every
    // /graphs/<anything>/paths is what let GID=GRAPH.graph_id (always undefined) pass here
    // while 404ing in the browser.
    const paths = u.match(/^\/graphs\/(.*)\/paths$/);
    if (paths) {
      if (paths[1] !== String(state.graph.id)) return res(404, { detail: "graph_not_found" });
      return res(201, { path_id: "p-" + (++state.pathSeq) });
    }
    if (u === "/exports" && method === "POST")
      return res(200, { approved_by_user: false, content: state.exportContent });
    if (u === "/compare" && method === "POST")
      return res(200, { rows: [{ labels: [state.compareLabel], hypothesis: "unsourced",
        evidence_count: 1 }] });
    return res(404, { detail: "stub: unrouted " + u });
  };
}

export const tick = (n = 3) => new Promise((r) => setTimeout(r, n));

export async function boot(fixture = {}, opts = {}) {
  const state = { calls: [], errors: [], pathSeq: 0,
    graph: makeGraph(fixture), intent: makeIntent(fixture),
    exportContent: fixture.exportContent ?? "benign export content",
    compareLabel: fixture.compareLabel ?? "benign compare label" };
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => state.errors.push(e));
  const dom = new JSDOM(opts.html ?? HTML, {
    runScripts: "dangerously",
    // resources is deliberately left unset => NOT "usable": no gstatic/firebase fetch,
    // no image loads. The page must initialise fully offline.
    url: "http://localhost/",
    pretendToBeVisual: true,
    virtualConsole: vc,
    beforeParse(window) {
      window.fetch = makeFetch(state);
      // firebase never loads (external script suppressed); FIREBASE_CONFIG is REPLACE_ME so
      // the page takes its local/dev branch, but stub it anyway so a config change can't
      // silently turn a bootstrap failure into a passing test.
      const authStub = { onIdTokenChanged() {}, signOut() {}, signInWithPopup() {},
        currentUser: null };
      window.firebase = { initializeApp() {}, auth: Object.assign(() => authStub,
        { GoogleAuthProvider: function () {} }) };
      window.alert = () => {};
      window.confirm = () => false;
      window.URL.createObjectURL = () => "blob:stub";
      window.URL.revokeObjectURL = () => {};
    },
  });
  await tick(5);
  return { dom, window: dom.window, document: dom.window.document, state };
}

// Snapshot of everything the XSS assertions compare against.
export function baseline(window) {
  const d = window.document;
  const handlerEls = new Set();
  for (const el of d.querySelectorAll("*")) {
    for (const a of el.attributes) if (a.name.toLowerCase().startsWith("on")) { handlerEls.add(el); break; }
  }
  return {
    scripts: d.querySelectorAll("script").length,
    svgs: d.querySelectorAll("svg").length,
    imgs: d.querySelectorAll("img").length,
    iframes: d.querySelectorAll("iframe").length,
    handlerEls,
  };
}

// A payload that only parsed into an inert element still counts as a miss unless we try
// to fire it. Provoke every element the page did NOT ship with.
export function provoke(window, base) {
  const d = window.document;
  for (const el of d.querySelectorAll("*")) {
    if (base.handlerEls.has(el)) continue;
    for (const a of Array.from(el.attributes)) {
      if (!a.name.toLowerCase().startsWith("on")) continue;
      try { el.dispatchEvent(new window.Event(a.name.slice(2), { bubbles: true })); } catch {}
    }
  }
  for (const el of d.querySelectorAll("img,iframe,object,embed,svg,body,video,audio")) {
    for (const t of ["error", "load"]) { try { el.dispatchEvent(new window.Event(t)); } catch {} }
  }
}

// analyze() bails on an empty prompt, so a test that forgets this proves nothing.
export function typePrompt(window, text = "how can AI agents improve cloud security?") {
  window.document.getElementById("prompt").value = text;
}

export function clickNode(window, i = 0) {
  const g = window.document.querySelectorAll("#svg g.node");
  if (!g[i]) throw new Error("draw() produced no clickable node group — flow never rendered");
  g[i].dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
}

export function detailButton(window, label) {
  for (const b of window.document.querySelectorAll("#detail button")) {
    if (b.textContent.includes(label)) return b;
  }
  throw new Error(`select() rendered no "${label}" button`);
}

export const click = (window, el) =>
  el.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));

// The single user journey both the corpus and the mutation test drive, so the mutation
// test really does validate the corpus's path and not a lookalike.
export async function driveFlow(ctx) {
  const { window } = ctx;
  typePrompt(window);
  await window.analyze();
  await window.approveExpand();
  clickNode(window);
  click(window, detailButton(window, "Save path"));
  await tick(5);
  return ctx.document;
}

// Reintroduces a known-bad version of one line in an in-memory copy of index.html — the
// pre-Strip innerHTML sinks, and the pre-fix `GRAPH.graph_id` reads. index.html on disk is
// never touched. Each entry is [current, broken]; the throw below turns a drifted anchor
// into a loud failure instead of a mutation test that silently proves nothing.
export function reVulnerableHtml(which) {
  const src = HTML;
  const muts = {
    detailCard: [
      "if(text!=null)e.textContent=text;",
      "if(text!=null)e.innerHTML=text;",
    ],
    keywordChip: [
      'const s=document.createElement("span");s.textContent=k;kwEl.appendChild(s);',
      'const s=document.createElement("span");s.innerHTML=k;kwEl.appendChild(s);',
    ],
    pruneMessage: [
      '$("detail").replaceChildren(el("div","empty","Pruned. Click another node."));',
      '$("detail").innerHTML=`<div class="empty">Pruned ${nid}. Click another node.</div>`;',
    ],
    // Not an XSS sink: the original GID bug. The serialized Graph has no `graph_id` key, so
    // both of these read undefined and every /graphs/{gid}/... call 404s.
    expandGraphId: ['GID=GRAPH.id;', 'GID=GRAPH.graph_id;'],
    refreshGraphId: ['GID=g.id;', 'GID=g.graph_id;'],
  };
  const [from, to] = muts[which];
  if (!src.includes(from)) {
    throw new Error(
      `mutation "${which}" no longer applies: index.html has changed and this anchor is gone:\n  ${from}\n` +
      "The mutation test can no longer prove the corpus detects regressions. Fix the anchor.");
  }
  return src.replace(from, to);
}
