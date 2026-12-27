import { chromium } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

const screens = [[360, 800], [390, 844], [1366, 768]];
const stages = ["product", "add", "cart", "checkout", "handoff"];

export function validate(config, allowed) {
  const target = new URL(config.product);
  if (!allowed || target.origin !== allowed || target.username || target.password ||
      (target.protocol !== "https:" && !(target.protocol === "http:" && target.hostname === "127.0.0.1"))) {
    throw Error("Confirm the exact HTTPS staging origin or local 127.0.0.1 origin.");
  }
  for (const key of stages) {
    if (typeof config[key + "Selector"] !== "string" || !config[key + "Selector"].trim())
      throw Error("Missing " + key + "Selector");
  }
  if (config.cartPost && new URL(config.cartPost, allowed).origin !== allowed)
    throw Error("Cart endpoint must be on the staging origin.");
}

export async function inspect(browser, config, allowed, timeout = 8000) {
  validate(config, allowed);
  const runs = [];
  for (const [width, height] of screens) {
    const context = await browser.newContext({ viewport: { width, height }, serviceWorkers: "block", acceptDownloads: false });
    let stage = "product";
    let blocked = false;
    let posted = false;
    try {
      await context.routeWebSocket("**/*", socket => { blocked = true; return socket.close(); });
      await context.route("**/*", async route => {
        const request = route.request();
        const url = new URL(request.url());
        const cart = !posted && config.cartPost && stage === "add" && request.method() === "POST" &&
          url.href === new URL(config.cartPost, allowed).href;
        if (url.origin === allowed && (request.method() === "GET" || cart)) {
          if (cart) posted = true;
          try {
            const response = await route.fetch({ maxRedirects: 0, timeout });
            if (response.status() < 300 || response.status() >= 400) {
              await route.fulfill({ response });
              return;
            }
          } catch {
            // A restricted or unreachable resource makes this run inconclusive.
          }
        }
        blocked = true;
        return route.abort().catch(() => undefined);
      });
      const page = await context.newPage();
      page.setDefaultTimeout(timeout);
      const response = await page.goto(config.product, { waitUntil: "domcontentloaded" });
      if (!response?.ok()) throw Error("Product unavailable");
      const visible = key => page.locator(config[key + "Selector"]).waitFor({ state: "visible" });
      await visible("product");
      if (await page.locator(config.cartSelector).isVisible() || await page.locator(config.handoffSelector).isVisible())
        throw Error("Use an empty cart and distinct checkout marker");
      stage = "add";
      await page.locator(config.addSelector).click();
      await visible("cart");
      stage = "cart";
      if (await page.locator(config.handoffSelector).isVisible()) throw Error("Checkout already visible");
      stage = "checkout";
      await page.locator(config.checkoutSelector).click();
      stage = "handoff";
      await visible("handoff");
      stage = "passed";
    } catch (error) {
      runs.push({ width, height, stage, blocked, error: error.name });
      continue;
    } finally {
      await context.close();
    }
    runs.push({ width, height, stage, blocked });
  }
  const summary = "Chromium viewport " + runs.map(r =>
    r.width + "x" + r.height + " " + (r.error ? "failed " : "") + r.stage + (r.blocked ? " restricted" : "")
  ).join(", ");
  return { checkedAt: new Date().toISOString(), summary, runs };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [, , file, flag, origin] = process.argv;
  if (!file || flag !== "--approved-staging" || !origin)
    throw Error("Usage: node scripts/agency-check.mjs config.json --approved-staging https://your-test-store.example");
  const config = JSON.parse(await readFile(file, "utf8"));
  validate(config, origin);
  const browser = await chromium.launch();
  try {
    const report = await inspect(browser, config, origin);
    console.log(JSON.stringify(report, null, 2));
    if (report.runs.some(run => run.error || run.blocked)) process.exitCode = 1;
  } finally {
    await browser.close();
  }
}
