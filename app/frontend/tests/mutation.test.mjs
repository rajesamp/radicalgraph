// MUTATION / SUITE-VALIDITY TEST.
//
// negative-control.test.mjs proves jsdom can execute a payload. This file proves the
// *corpus's own user journey* catches a real regression: it re-introduces each pre-Strip
// innerHTML sink in an in-memory copy of index.html (the file on disk is never modified),
// runs the exact same driveFlow() the corpus uses, and asserts the page gets popped.
//
// If any test here fails, xss.test.mjs is green for the wrong reason.
import test from "node:test";
import assert from "node:assert/strict";
import { boot, baseline, provoke, click, driveFlow, detailButton, tick,
  reVulnerableHtml } from "./harness.mjs";

const LOUD = (sink) =>
  `\n\n!!!! MUTATION TEST FAILED !!!!\nThe "${sink}" sink was deliberately made vulnerable ` +
  "again and the corpus's own journey did NOT detect it.\nxss.test.mjs cannot catch a " +
  "regression in this sink; its green result there is meaningless.\n";

test("MUTATION: innerHTML back in the detail card is caught", async () => {
  const ctx = await boot({ label: '<img src=x onerror="window.__pwned=1">' },
    { html: reVulnerableHtml("detailCard") });
  const base = baseline(ctx.window);
  await driveFlow(ctx);
  provoke(ctx.window, base);
  assert.ok(ctx.document.querySelectorAll("#detail img").length > 0, LOUD("detail card"));
  assert.equal(ctx.window.__pwned, 1, LOUD("detail card"));
});

test("MUTATION: innerHTML back in the keyword chips is caught", async () => {
  const ctx = await boot({ intentKeyword: '<img src=x onerror="window.__pwned=1">' },
    { html: reVulnerableHtml("keywordChip") });
  const base = baseline(ctx.window);
  await driveFlow(ctx);
  provoke(ctx.window, base);
  assert.ok(ctx.document.querySelectorAll("#kw img").length > 0, LOUD("keyword chips"));
  assert.equal(ctx.window.__pwned, 1, LOUD("keyword chips"));
});

test("MUTATION: a template-literal innerHTML back in doPrune is caught", async () => {
  const ctx = await boot({ nodeId: '<img src=x onerror="window.__pwned=1">' },
    { html: reVulnerableHtml("pruneMessage") });
  const base = baseline(ctx.window);
  await driveFlow(ctx);
  click(ctx.window, detailButton(ctx.window, "Prune"));
  await tick(5);
  provoke(ctx.window, base);
  assert.ok(ctx.document.querySelectorAll("#detail img").length > 0, LOUD("doPrune message"));
  assert.equal(ctx.window.__pwned, 1, LOUD("doPrune message"));
});

test("MUTATION: the unmodified page is NOT popped by the same journey", async () => {
  // Control for the controls: same payload, same journey, real index.html.
  const ctx = await boot({ label: '<img src=x onerror="window.__pwned=1">' });
  const base = baseline(ctx.window);
  await driveFlow(ctx);
  provoke(ctx.window, base);
  assert.equal(ctx.window.__pwned, undefined);
  assert.equal(ctx.document.querySelectorAll("img").length, 0);
});
