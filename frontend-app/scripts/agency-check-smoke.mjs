import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { chromium } from "@playwright/test";
import { inspect, validate } from "./agency-check.mjs";

test("reject unapproved targets before navigation", () => {
  for (const product of ["https://other.invalid", "https://abc@shop.invalid", "http://shop.invalid"]) {
    assert.throws(() => validate({ product }, "https://shop.invalid"), /origin/);
  }
});

test("three viewports, mobile-only regression, restricted resource and no order", async t => {
  let orders = 0;
  const server = createServer((req, res) => {
    if (req.url === "/order") orders++;
    if (req.url === "/redirect") { res.writeHead(302, { Location: "/order" }); return res.end(); }
    res.setHeader("Content-Type", "text/html");
    res.end(`<main>Product</main>
    <button id="add" onclick="document.querySelector('#item').hidden=false">Add</button>
    <div id="item" hidden>Item<button id="go" onclick="document.querySelector('#pay').hidden=false">Checkout</button></div>
    <form hidden id="pay" action="/order"><button>Pay</button></form>
    ${req.url === "/broken" ? '<style>@media(max-width:370px){#go{display:none}}</style>' : ''}
    ${req.url === "/restricted" ? '<script>fetch("/order",{method:"POST"})</script>' : ''}`);
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  t.after(() => server.close());
  const origin = "http://127.0.0.1:" + server.address().port;
  const browser = await chromium.launch();
  t.after(() => browser.close());
  for (const path of ["/", "/broken", "/restricted"]) {
    const report = await inspect(browser, {product: origin + path, productSelector: "main",
      addSelector: "#add", cartSelector: "#item", checkoutSelector: "#go", handoffSelector: "#pay"}, origin, 1800);
    assert.deepEqual(report.runs.map(r => r.stage), [path === "/broken" ? "checkout" : "passed", "passed", "passed"]);
    assert.ok(report.runs.every(r => r.blocked === (path === "/restricted")));
    assert.ok(!report.summary.includes(origin));
  }
  const redirected = await inspect(browser, {product: origin + "/redirect", productSelector: "main",
    addSelector: "#add", cartSelector: "#item", checkoutSelector: "#go", handoffSelector: "#pay"}, origin, 1800);
  assert.ok(redirected.runs.every(run => run.blocked && run.error));
  assert.equal(orders, 0);
});
