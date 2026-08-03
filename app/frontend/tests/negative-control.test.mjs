// NEGATIVE CONTROL.
//
// If these fail, xss.test.mjs is worthless: it would be reporting "no execution" from a
// harness that is physically incapable of executing anything. Read the failure text.
import test from "node:test";
import assert from "node:assert/strict";
import { boot, baseline, provoke } from "./harness.mjs";

const LOUD = (why) =>
  "\n\n!!!! NEGATIVE CONTROL FAILED !!!!\n" + why +
  "\nThe jsdom harness cannot observe XSS execution, so EVERY assertion in " +
  "xss.test.mjs is a false pass. Do not trust this suite until this test is green.\n";

test("NEGATIVE CONTROL: innerHTML into the real #detail sink fires an inline handler", async () => {
  const { window, document } = await boot();
  const base = baseline(window);
  // Exactly the payload and exactly the container the Strip phase converted to textContent.
  document.getElementById("detail").innerHTML = '<img src=x onerror="window.__pwned=1">';
  const img = document.querySelector("#detail img");
  assert.ok(img, LOUD("innerHTML did not even parse the payload into an <img> element."));
  assert.ok(document.querySelectorAll("img").length > base.imgs,
    LOUD("the img element counter cannot see a newly created img."));
  provoke(window, base);
  assert.equal(window.__pwned, 1,
    LOUD("an inline onerror= handler injected via innerHTML did not run when provoked."));
});

test("NEGATIVE CONTROL: the historic doPursue('${n.id}') attribute-breakout sink fires", async () => {
  const { window, document } = await boot();
  const base = baseline(window);
  const nid = "'); window.__pwned=1; ('";
  // Reconstruction of the pre-Strip sink, verbatim in shape. index.html no longer does this;
  // the point is to prove the harness would catch it if it came back.
  document.getElementById("detail").innerHTML =
    `<button onclick="doPursue('${nid}')">Pursue</button>`;
  document.querySelector("#detail button")
    .dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
  assert.equal(window.__pwned, 1,
    LOUD("an attribute-breakout through an onclick= template did not execute."));
});

test("NEGATIVE CONTROL: script text executes in this window at all", async () => {
  const { window, document } = await boot();
  const s = document.createElement("script");
  s.textContent = "window.__pwned=1";
  document.body.appendChild(s);
  assert.equal(window.__pwned, 1,
    LOUD("script contents do not execute in this jsdom window (runScripts misconfigured)."));
});

test("NEGATIVE CONTROL: window.__pwned is per-window, not leaked between boots", async () => {
  const a = await boot();
  a.window.__pwned = 1;
  const b = await boot();
  assert.equal(b.window.__pwned, undefined,
    LOUD("a pwn in one test window leaked into another; results are not isolated."));
});
