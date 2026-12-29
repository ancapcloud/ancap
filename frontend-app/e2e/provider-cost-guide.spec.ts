import { expect, test } from "@playwright/test";

test("provider guides are present in initial HTML in all supported languages", async ({ request }) => {
  const cases = [
    ["en", "How to estimate your electricity break-even", "Before you connect a device"],
    ["ru", "Как оценить окупаемость электричества", "Перед подключением устройства"],
    ["uk", "Як оцінити окупність електроенергії", "Перед підключенням пристрою"],
    ["de", "So berechnen Sie die Deckung der Stromkosten", "Vor dem Verbinden eines Geräts"],
    ["zh-Hant", "如何估算電費損益平衡", "連接裝置之前"],
  ] as const;
  for (const [lang, calc, connect] of cases) {
    for (const [path, heading, dest] of [
      ["/earn-calculator", calc, "/connect-earn"],
      ["/connect-earn", connect, "/earn-calculator"],
    ]) {
      const response = await request.get(path, { headers: { Cookie: "ancap-lang=" + lang } });
      expect(response.status(), lang + path).toBe(200);
      const html = await response.text();
      const main = html.split("<main")[1]?.split("</main>")[0] ?? "";
      expect(main, lang + path).toContain(heading);
      expect(main, lang + path).toContain('href="' + dest + '"');
      expect(html.split("</head>")[0]).toContain('rel="canonical" href="https://ancap.cloud' + path + '"');
    }
  }
});

test("electricity break-even uses the assumed paid hours, without placing an order", async ({ page }) => {
  const writes: string[] = [];
  await page.route("**/v1/**", route => {
    if (route.request().method() === "POST") writes.push(route.request().url());
    return route.fulfill({ status: 401, json: {} });
  });
  await page.goto("/earn-calculator");
  const cookies = page.getByRole("button", { name: "Necessary only", exact: true });
  if (await cookies.isVisible().catch(() => false)) await cookies.click();
  const results = page.locator("section[aria-live=polite]");
  await expect(results).toContainText("Not applicable: no paid hours");
  await expect(results).toContainText("€10.80");
  await page.getByLabel("Paid share of online hours, %").fill("25");
  await expect(results).toContainText("Assumed paid hours · 60");
  await expect(results).toContainText("Electricity-only break-even per paid hour (approx.) · €0.18");
  await page.getByLabel("Payout per paid hour, €").fill("0.18");
  await expect(results).toContainText("After power costs · €0.00");
  await page.getByLabel("Paid share of online hours, %").fill("101");
  await expect(results).toContainText("Check inputs");
  expect(writes).toEqual([]);
});
