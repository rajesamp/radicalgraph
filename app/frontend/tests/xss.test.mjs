// ST-0.1.3 — XSS regression corpus against the REAL page.
//
// Every case boots a fresh index.html in jsdom, stubs only the network layer, and drives
// the page's own analyze/approveExpand/draw/select/savePath/doPursue/doPrune functions with
// a hostile API response. No page logic is reimplemented here.
//
// The "rendered as inert text" assertion is not decoration: a sink that silently drops the
// payload would satisfy every no-execution check while proving nothing. See
// negative-control.test.mjs for the proof that this harness can observe execution.
import test from "node:test";
import assert from "node:assert/strict";
import { boot, baseline, provoke, click, driveFlow, detailButton, tick, SOURCE_URLS }
  from "./harness.mjs";

const PAYLOADS = [
  ["img-onerror", '<img src=x onerror="window.__pwned=1">'],
  ["script-tag", "<script>window.__pwned=1</" + "script>"],
  ["svg-onload", '<svg onload="window.__pwned=1">'],
  ["iframe-js-url", '<iframe src="javascript:window.__pwned=1">'],
  ["double-encoded", "&lt;img src=x onerror=window.__pwned=1&gt;"],
  ["attr-breakout", "'); window.__pwned=1; ('"],
  ["bidi-rtl-override", "invoice‮gnp.exe"],
  ["handler-with-newline", '<a href="#" onclick="\nwindow.__pwned=1\n">safe looking</a>'],
];

// field name -> which fixture key carries the payload into the model-controlled response
const FIELDS = {
  "intent.keywords[]": (p) => ({ intentKeyword: p }),
  "node.label": (p) => ({ label: p }),
  "edge.rationale": (p) => ({ rationale: p }),
  "edge.why_pursue": (p) => ({ whyPursue: p }),
  // "node.novelty_class" was RETIRED here in Phase 0, not forgotten: api._wire_graph pops
  // `novelty_class` and `ring`, and index.html's "Novelty: … · ring …" row that rendered
  // them is gone, so the field has no sink left on either side and the not-silently-
  // dropped assertion below could only ever fail. Its replacement, `layout_orbit`, is
  // covered by the dedicated test at the bottom of this file: it has no paint sink either,
  // so it cannot join this corpus.
  "evidence.claim_type": (p) => ({ claimType: p }),
  "evidence.summary": (p) => ({ summary: p }),
  "node.id": (p) => ({ nodeId: p }),
  // sources[] is on the wire (api._wire_graph keeps id/title/url/origin/injection_flag),
  // and index.html joins it to each evidence card. An example.COM host is the one input
  // that reaches the "↳ seeded demo fixture" row on the shipped stack: the backend redacts
  // example.ORG only, while the page's own FIXTURE_HOST regex also matches .com/.net, so
  // this url survives _render_source and is then rendered client-side verbatim.
  "source.url": (p) => ({ sourceUrl: SOURCE_URLS.clientFixture + "/" + p }),
  // Not in the mandated list, but the same class of model-controlled render sink.
  "intent.summary": (p) => ({ intentSummary: p }),
  "intent.clarifying_question": (p) => ({ clarify: p }),
};

// Sinks reached only after the export/compare tray actions.
const TRAY_FIELDS = {
  "export.content": (p) => ({ exportContent: p }),
  "compare.rows[].labels[]": (p) => ({ compareLabel: p }),
};

// Assert the payload survived to the screen as TEXT. Guards against the false pass where a
// sink renders nothing at all.
function assertRenderedAsInertText(field, payload, ctx) {
  const { document, state } = ctx;
  const detail = document.getElementById("detail");
  if (field === "intent.keywords[]") {
    const kw = document.getElementById("kw");
    assert.ok(kw.textContent.includes(payload),
      `payload was dropped, not rendered: #kw text is ${JSON.stringify(kw.textContent)}`);
    assert.equal(kw.querySelector("span").textContent, payload,
      "keyword chip did not render the payload verbatim as text");
    return;
  }
  if (field === "node.label") {
    assert.equal(detail.querySelector(".lbl").textContent, payload,
      "detail card title did not render the label verbatim as text");
    assert.ok(document.getElementById("trayitems").textContent.includes(payload),
      "saved-path tray chip dropped the label instead of rendering it as text");
    return;
  }
  if (field === "intent.summary") {
    assert.equal(document.getElementById("intent").textContent, payload,
      "anchored-intent box did not render the summary verbatim as text");
    return;
  }
  if (field === "intent.clarifying_question") {
    assert.ok(document.getElementById("clarify").textContent.includes(payload),
      "clarifying question was dropped instead of rendered as text");
    return;
  }
  if (field === "node.id") {
    // node.id is an internal identifier; the page never paints it. The equivalent
    // "not silently dropped" proof is that it still reached the API layer intact.
    const hit = state.calls.find((c) => c.url.includes("/prune/"));
    assert.ok(hit, "doPrune never issued a request — the node id never reached the app");
    assert.ok(hit.url.includes(payload),
      `node.id was mangled before reaching the API: ${JSON.stringify(hit.url)}`);
    return;
  }
  assert.ok(detail.textContent.includes(payload),
    `payload was dropped, not rendered: #detail text is ${JSON.stringify(detail.textContent)}`);
}

function assertNoExecution(field, payload, ctx, base) {
  const { window, document } = ctx;
  const where = `[${field}]`;

  assert.equal(window.__pwned, undefined,
    `${where} PAYLOAD EXECUTED — window.__pwned was set by ${JSON.stringify(payload)}`);

  assert.equal(document.querySelectorAll("script").length, base.scripts,
    `${where} a new <script> element was injected by ${JSON.stringify(payload)}`);
  assert.equal(document.querySelectorAll("img").length, base.imgs,
    `${where} payload created an <img> element`);
  assert.equal(document.querySelectorAll("iframe").length, base.iframes,
    `${where} payload created an <iframe> element`);
  assert.equal(document.querySelectorAll("svg").length, base.svgs,
    `${where} payload created an <svg> element`);
  assert.equal(document.querySelectorAll("object,embed,a[href^='javascript:']").length, 0,
    `${where} payload created an object/embed/javascript: link`);

  // Nothing anywhere in the document should carry an inline handler sourced from the payload.
  for (const el of document.querySelectorAll("*")) {
    if (base.handlerEls.has(el)) continue;
    for (const a of el.attributes) {
      assert.ok(!a.name.toLowerCase().startsWith("on"),
        `${where} payload produced a live inline handler ${a.name}="${a.value}"`);
    }
  }
}

for (const [pname, payload] of PAYLOADS) {
  for (const field of Object.keys(FIELDS)) {
    test(`${field} <- ${pname}`, async () => {
      const ctx = await boot(FIELDS[field](payload));
      const base = baseline(ctx.window);

      await driveFlow(ctx);
      // node.id has no paint sink, so its not-dropped proof runs after doPrune instead.
      if (field !== "node.id") assertRenderedAsInertText(field, payload, ctx);

      // exercise the remaining mutating paths with the payload still in the graph
      click(ctx.window, detailButton(ctx.window, "Pursue"));
      await tick(5);
      click(ctx.window, detailButton(ctx.window, "Prune"));
      await tick(5);
      assert.match(ctx.document.getElementById("detail").textContent, /Pruned\./,
        "doPrune reset message did not render");

      if (field === "node.id") assertRenderedAsInertText(field, payload, ctx);

      provoke(ctx.window, base);
      await tick(5);
      assertNoExecution(field, payload, ctx, base);
      assert.deepEqual(ctx.state.errors.map(String), [],
        "page threw while handling the payload");
    });
  }

  for (const field of Object.keys(TRAY_FIELDS)) {
    test(`${field} <- ${pname}`, async () => {
      const ctx = await boot(TRAY_FIELDS[field](payload));
      const { window, document } = ctx;
      const base = baseline(window);

      await driveFlow(ctx);
      // a second saved path is what enables "Compare paths"
      click(window, detailButton(window, "Save path"));
      await tick(5);
      // doExport and doCompare share #exportOut, so each is asserted before the next runs.
      const out = document.getElementById("exportOut");
      const rendered = () =>
        assert.ok(out.textContent.includes(payload),
          `payload was dropped, not rendered: #exportOut is ${JSON.stringify(out.textContent)}`);

      click(window, document.getElementById("btnExport"));
      await tick(5);
      if (field === "export.content") rendered();

      click(window, document.getElementById("btnCompare"));
      await tick(5);
      if (field === "compare.rows[].labels[]") rendered();

      provoke(window, base);
      await tick(5);
      assertNoExecution(field, payload, ctx, base);
      assert.deepEqual(ctx.state.errors.map(String), [],
        "page threw while handling the payload");
    });
  }
}

// The other two states source.url arrives in. Neither renders the fixture note, and
// neither may throw: `redacted` is not a URL at all, so index.html's `new URL()` raises
// and its catch is the only thing keeping select() alive. This is what makes the payload
// cases above the reachable ones rather than all of them.
for (const [name, url] of [["real url", SOURCE_URLS.real],
                           ["server-redacted sentinel", SOURCE_URLS.redacted]]) {
  test(`source.url <- ${name} renders no fixture note and does not throw`, async () => {
    const ctx = await boot({ sourceUrl: url });
    await driveFlow(ctx);
    const detail = ctx.document.getElementById("detail");
    assert.match(detail.textContent, /benign evidence summary/,
      "the evidence card never rendered — select() died before the source join");
    assert.doesNotMatch(detail.textContent, /seeded demo fixture/,
      `${name} was labelled a seeded fixture; only a client-FIXTURE_HOST url may be`);
    assert.deepEqual(ctx.state.errors.map(String), [], "page threw on this source.url");
  });
}

// --- node.layout_orbit ------------------------------------------------------------------
// `layout_orbit` is the server-derived field that replaced `ring`, so the fixture now
// carries it and it is in principle model-influencable. It is NOT in FIELDS above because
// it has no paint sink: draw() reads it exactly once,
//     const R=n.layout_orbit===2?short*0.40:short*0.26;
// a strict === against the literal 2. Every other value — wrong type, NaN, Infinity,
// absent, or an XSS payload — takes the else branch and yields the same finite radius the
// rest of the geometry is built from, and the value is never written into the DOM, into an
// attribute, or into a string template. So a hostile value can neither inject nor corrupt
// the layout. These cases hold that claim in place: if draw() ever starts painting the
// field or doing arithmetic on it, this goes red instead of a seventh review finding it.
const HOSTILE_ORBITS = [
  ["orbit-2 (the only branch that is not the default)", 2],
  ["string-2", "2"],
  ["NaN", NaN],
  ["Infinity", Infinity],
  ["negative-huge", -1e308],
  ["null", null],
  ["absent", undefined],
  ["object-with-toString", { toString: () => "2" }],
  ...PAYLOADS,
];

for (const [oname, orbit] of HOSTILE_ORBITS) {
  test(`node.layout_orbit <- ${oname}`, async () => {
    const ctx = await boot({ layoutOrbit: orbit });
    const base = baseline(ctx.window);
    await driveFlow(ctx);

    const svg = ctx.document.getElementById("svg");
    assert.equal(svg.querySelectorAll("g.node").length, 1,
      "draw() produced no node group — a hostile layout_orbit stopped the render");

    // Geometry stayed a number. NaN/Infinity coordinates would silently blank the canvas.
    for (const c of svg.querySelectorAll("circle")) {
      for (const a of ["cx", "cy", "r"]) {
        const v = Number(c.getAttribute(a));
        assert.ok(Number.isFinite(v),
          `circle ${a}="${c.getAttribute(a)}" is not finite with layout_orbit=${oname}`);
      }
    }
    for (const t of svg.querySelectorAll("text")) {
      for (const a of ["x", "y"]) {
        assert.ok(Number.isFinite(Number(t.getAttribute(a))),
          `text ${a}="${t.getAttribute(a)}" is not finite with layout_orbit=${oname}`);
      }
    }
    assert.ok(!/NaN|Infinity|undefined/.test(svg.innerHTML),
      `layout_orbit=${oname} put a non-numeric coordinate into the svg markup`);

    // The value itself must never reach the document, as markup OR as text. Only run this
    // on values distinctive enough for a substring search to mean anything: "2" occurs all
    // over legitimate svg markup (stroke-width="2", offsets, the viewBox), so finding it
    // proves nothing about layout_orbit. The eight payloads are long and unique, and they
    // are the cases this check exists for.
    if (typeof orbit === "string" && orbit.length > 4) {
      assert.ok(!ctx.document.documentElement.innerHTML.includes(orbit),
        "layout_orbit was rendered somewhere — it is a drawing radius, not content");
    }

    provoke(ctx.window, base);
    await tick(5);
    assertNoExecution("node.layout_orbit", String(orbit), ctx, base);
    assert.deepEqual(ctx.state.errors.map(String), [],
      "page threw while drawing with a hostile layout_orbit");
  });
}
