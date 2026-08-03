// REGRESSION: the graph id the page addresses /graphs/{gid}/... with.
//
// The bug this file pins: index.html read `GRAPH.graph_id`, but the serialized Graph keys
// its id as `id` (models.Graph.id -> api._wire_graph -> to_dict; contracts/api.md's Graph
// object). `graph_id` only ever appears in the SSE `done` event and the pursue response,
// neither of which this client reads. So GID was always undefined, savePath() issued
// POST /graphs/undefined/paths, the backend answered 404 graph_not_found, and Save path —
// with Export and Compare behind it — was dead in the browser.
//
// Two things kept the old suite green while the app was broken: the fixture said
// `graph_id`, and the fetch stub answered /graphs/<anything>/paths with a 201. Both are
// fixed in harness.mjs; the tests below assert on the URL itself so a stub that gets
// sloppy again cannot hide the same class of bug.
import test from "node:test";
import assert from "node:assert/strict";
import { boot, makeGraph, driveFlow, clickNode, detailButton, click, tick,
  reVulnerableHtml } from "./harness.mjs";

const pathCalls = (ctx) => ctx.state.calls.filter((c) => /\/paths$/.test(c.url));
const trayLabels = (ctx) =>
  [...ctx.document.querySelectorAll("#trayitems .trayitem")].map((e) => e.textContent);

test("fixture graph is keyed the way the wire keys it: `id`, never `graph_id`", () => {
  const g = makeGraph();
  assert.equal(typeof g.id, "string",
    "makeGraph() must expose the graph id as `id` — that is the key api._wire_graph emits");
  assert.equal("graph_id" in g, false,
    "makeGraph() must NOT carry `graph_id`; a fixture that does re-hides the original bug");
});

test("savePath posts to the graph's real id, not /graphs/undefined/paths", async () => {
  const ctx = await boot({ graphId: "g-live-42" });
  await driveFlow(ctx);

  const calls = pathCalls(ctx);
  assert.equal(calls.length, 1, "savePath issued no POST — the Save path button never fired");
  assert.equal(calls[0].url, "/graphs/g-live-42/paths",
    `savePath addressed the wrong graph: ${JSON.stringify(calls[0].url)}`);
  assert.equal(calls[0].method, "POST");
  assert.ok(!ctx.state.calls.some((c) => c.url.includes("/graphs/undefined/")),
    "some call went to /graphs/undefined/ — GID is being read off a key the wire does not have");
});

test("a successful save fills the tray and unlocks Export, then Compare on the second", async () => {
  const ctx = await boot();
  await driveFlow(ctx);

  assert.deepEqual(trayLabels(ctx), ["◆ Benign direction"],
    "the saved-path tray stayed empty — savePath threw before reaching the tray");
  assert.equal(ctx.document.getElementById("btnExport").disabled, false,
    "Export is still disabled after a save; the 404 path is what used to leave it that way");
  assert.equal(ctx.document.getElementById("btnCompare").disabled, true,
    "Compare must stay disabled until a second path is saved");

  click(ctx.window, detailButton(ctx.window, "Save path"));
  await tick(5);
  assert.equal(pathCalls(ctx).length, 2, "the second save issued no POST");
  assert.equal(ctx.document.getElementById("btnCompare").disabled, false,
    "Compare is still disabled after two saved paths");
});

test("refreshGraph re-points GID at the graph the mutating call returned", async () => {
  const ctx = await boot({ graphId: "g-1" });
  ctx.window.document.getElementById("prompt").value = "how can AI agents improve cloud security?";
  await ctx.window.analyze();
  await ctx.window.approveExpand();

  // Pursue re-anchors and returns a NEW graph. The stub hands back state.graph, so moving
  // its id here is what a real re-anchor does — and it is the only way to tell a
  // refreshGraph that reads `id` apart from one that happens to inherit expand's value.
  ctx.state.graph.id = "g-2";
  clickNode(ctx.window);
  click(ctx.window, detailButton(ctx.window, "Pursue"));
  await tick(5);

  clickNode(ctx.window);
  click(ctx.window, detailButton(ctx.window, "Save path"));
  await tick(5);

  const calls = pathCalls(ctx);
  assert.equal(calls.length, 1, "savePath issued no POST after a pursue");
  assert.equal(calls[0].url, "/graphs/g-2/paths",
    `refreshGraph left GID on the pre-pursue graph: ${JSON.stringify(calls[0].url)}`);
});

// --- suite validity -------------------------------------------------------------------
// Same contract as mutation.test.mjs: put the bug back in an in-memory copy of index.html
// and prove these assertions go red. If a mutation passes, the tests above are green for
// the wrong reason and pin nothing.
const LOUD = (which) =>
  `\n\n!!!! MUTATION TEST FAILED !!!!\nThe "${which}" read was deliberately reverted to ` +
  "GRAPH.graph_id and the save-path assertions did NOT detect it.\npath-save.test.mjs " +
  "cannot catch a regression of the original GID bug.\n";

// savePath() is called directly here rather than through its button: the mutated page
// makes it REJECT (404), and the button's `onclick=()=>savePath()` floats that promise,
// which node's runner would report as an unhandled rejection instead of a caught mutation.
// The click path is what the four tests above drive; this is the same function.
async function toSaveButton(ctx) {
  ctx.window.document.getElementById("prompt").value = "how can AI agents improve cloud security?";
  await ctx.window.analyze();
  await ctx.window.approveExpand();
  clickNode(ctx.window);            // select() sets lastNode; savePath() bails without it
}

test("MUTATION: GID=GRAPH.graph_id in approveExpand is caught", async () => {
  const ctx = await boot({}, { html: reVulnerableHtml("expandGraphId") });
  await toSaveButton(ctx);

  await assert.rejects(() => ctx.window.savePath(), /404/, LOUD("approveExpand"));
  assert.deepEqual(pathCalls(ctx).map((c) => c.url), ["/graphs/undefined/paths"],
    LOUD("approveExpand"));
  assert.deepEqual(trayLabels(ctx), [], LOUD("approveExpand"));
  assert.equal(ctx.document.getElementById("btnExport").disabled, true, LOUD("approveExpand"));
});

test("MUTATION: GID=g.graph_id in refreshGraph is caught", async () => {
  const ctx = await boot({}, { html: reVulnerableHtml("refreshGraphId") });
  await toSaveButton(ctx);          // approveExpand is unmutated: GID is correct here
  click(ctx.window, detailButton(ctx.window, "Pursue"));   // mutated refreshGraph clears it
  await tick(5);
  clickNode(ctx.window);

  await assert.rejects(() => ctx.window.savePath(), /404/, LOUD("refreshGraph"));
  assert.deepEqual(pathCalls(ctx).map((c) => c.url), ["/graphs/undefined/paths"],
    LOUD("refreshGraph"));
  assert.deepEqual(trayLabels(ctx), [], LOUD("refreshGraph"));
});
