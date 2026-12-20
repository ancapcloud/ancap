import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page, context, baseURL }, info) => {
  const lang = info.title.startsWith("Russian") ? "ru" : "en";
  await context.addCookies([{ name: "ancap-lang", value: lang, url: baseURL! }]);
  await page.addInitScript(language => {
    localStorage.setItem("ancap-lang-v3", language);
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({ necessary: true, analytics: false, marketing: false }));
  }, lang);
});

const offer = {
  id: "listing", model: "test-model", price_eur: "0.13",
  checked_at: "2026-12-01T10:00:00Z", latency_ms: 52,
  per_request: { charge_acp: "13.00", racp_equivalent: "130.00", fee_acp: "1.30", provider_acp: "11.70" },
};

test("Russian catalog can recover from a temporary API failure", async ({page}) => {
  await page.route("**/v1/**", route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (url.pathname.endsWith("/ai-models")) return route.fulfill({json:[offer]});
    return route.fulfill({json:{items:[]}});
  });
  await page.route("**/v1/ai-models?**", route => route.fulfill({status:503, json:{}}), {times:1});
  await page.goto("/ai/models");
  await expect(page.locator("main [role=alert]")).toBeVisible();
  await page.getByRole("button", {name:"Обновить", exact:true}).click();
  await expect(page.locator("main article")).toContainText("130.00 rACP");
});

test("guest sees estimates and can page through the mobile catalog", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.route("**/v1/**", route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (url.pathname.endsWith("/ai-models")) {
      const offset = Number(url.searchParams.get("offset"));
      return route.fulfill({ json: Array.from({length: 13 - offset}, (_, i) =>
        ({...offer, id: String(i + offset), model: "Model " + (i + offset)})) });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/ai/models");
  await expect(page.getByText("11.70 ACP").first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in to list a model" })).toBeVisible();
  await expect(page.locator("main article")).toHaveCount(12);
  await page.getByRole("button", {name: "Next", exact: true}).click();
  await expect(page.getByRole("heading", { name: "Model 12" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("offers stay private until explicit publication and can be removed", async ({page}) => {
  let status = "";
  const checks: unknown[] = [];
  await page.route("**/v1/**", route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "owner", display_name: "Seller", email: "seller@example.test" });
    if (path.endsWith("/workflow-ops")) return ok({ connections: [
      { id:"connection", name:"My connection", kind:"anthropic", credential_stored:true }
    ], runs:[], projects:[], automations:[] });
    if (path.endsWith("/ai-models")) return ok(status === "published" ? [offer] : []);
    if (path.endsWith("/ai-providers")) {
      if (request.method() === "POST") {
        expect(request.postDataJSON()).toEqual({ connection_id: "connection", price_eur: "0.13" });
        status = "pending";
      }
      return ok(status ? [{...offer, connection_id:"connection", status}] : []);
    }
    if (path.endsWith("/listing/checks")) {
      checks.push(request.postDataJSON());
      status = request.postDataJSON().publish_on_success ? "published" : "verified";
      return ok({status});
    }
    if (path.endsWith("/listing") && request.method() === "DELETE") {
      status = "";
      return route.fulfill({status:204});
    }
    return ok({items:[]});
  });
  await page.goto("/ai/models");
  await page.getByLabel("Studio connection").selectOption("connection");
  await page.getByLabel("EUR per request").fill("0.13");
  await page.getByRole("button", {name:"Create private offer"}).click();
  await page.getByRole("button", {name:"Check privately"}).click();
  await expect(page.getByText(/My connection · Verified privately/)).toBeVisible();
  await expect(page.locator("main article")).toHaveCount(0);
  await page.getByRole("button", {name:"Check and publish for 24 hours"}).click();
  await expect(page.locator("main article")).toHaveCount(1);
  expect(checks).toEqual([false,true].map(publish_on_success => ({confirm_provider_call:true,publish_on_success})));
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", {name:"Remove offer"}).click();
  await expect(page.getByLabel("Studio connection")).toBeVisible();
  await expect(page.locator("main article")).toHaveCount(0);
  await page.getByRole("link", {name:/Connect my AI/}).click();
  await expect(page).toHaveURL(/studio\?connect=anthropic/);
  await expect(page.locator('select').filter({has:page.locator('option[value="anthropic"]')})).toHaveValue("anthropic");
});
