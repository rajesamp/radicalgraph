// Gate test: if the page's top-level script throws inside jsdom, every XSS assertion in
// xss.test.mjs would pass vacuously. This file fails loudly when the harness is a lie.
import test from "node:test";
import assert from "node:assert/strict";
import { boot, clickNode, detailButton, tick, typePrompt } from "./harness.mjs";

test("index.html initialises offline with no uncaught script errors", async () => {
  const { window, state } = await boot();
  assert.deepEqual(state.errors.map(String), [], "page threw during bootstrap");
  for (const fn of ["analyze", "approveExpand", "draw", "select", "doPursue", "doPrune",
    "savePath", "api", "wrap"]) {
    assert.equal(typeof window[fn], "function", `page did not define ${fn}()`);
  }
  assert.equal(window.document.getElementById("appGrid").style.display, "grid",
    "app grid never became visible — dev-mode branch did not run");
  assert.ok(state.calls.some((c) => c.url === "/config"),
    "the page's /config probe never reached the stubbed fetch");
});

test("the real analyze -> expand -> select -> pursue -> prune flow runs end to end", async () => {
  const { window, document, state } = await boot();
  typePrompt(window);
  await window.analyze();
  assert.equal(document.getElementById("intentBox").style.display, "block");
  assert.equal(document.getElementById("kw").children.length, 2);

  await window.approveExpand();
  assert.equal(document.querySelectorAll("#svg g.node").length, 1, "draw() rendered no nodes");

  clickNode(window);
  assert.match(document.getElementById("detail").textContent, /Benign direction/);
  assert.match(document.getElementById("detail").textContent, /benign evidence summary/);

  detailButton(window, "Pursue").dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
  await tick(5);
  assert.ok(state.calls.some((c) => c.url.includes("/pursue/")), "doPursue never called the API");

  detailButton(window, "Prune").dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
  await tick(5);
  assert.match(document.getElementById("detail").textContent, /Pruned\. Click another node\./);
});
