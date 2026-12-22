import { test, expect } from "@playwright/test";

test("local comparison detects conflicts without a provider call or checkout", async ({page, context, baseURL}) => {
  await context.addCookies([{ name: "ancap-lang", value: "en", url: baseURL! }]);
  await page.addInitScript(() => {
    localStorage.setItem("ancap-lang-v3", "en");
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({ necessary: true, analytics: false, marketing: false }));
  });
  const calls: string[] = [];
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (req.method() !== "GET") calls.push(path);
    return route.fulfill({ json: [] });
  });
  await page.goto("/ai/models");
  const tool = page.locator("#local-claim-comparison");
  await tool.locator("summary").click();
  await tool.getByLabel("Required fields (comma-separated)").fill("price,delivery");
  await tool.getByLabel("Known source IDs (comma-separated)").fill("A,B");
  const answer = (value: string) => JSON.stringify([{field:"price",value,sources:["A","B"]},{field:"delivery",value:null,sources:[]}]);
  await tool.getByLabel("Answer 1 (JSON)").fill(answer("20"));
  await tool.getByLabel("Answer 2 (JSON)").fill(answer("200"));
  await tool.getByRole("button",{name:"Add answer"}).click();
  await tool.getByLabel("Answer 3 (JSON)").fill(answer("20"));
  await tool.getByRole("button",{name:"Check locally"}).click();
  await expect(tool.getByText("price · Conflict — needs review")).toBeVisible();
  await expect(tool.getByText("delivery · All unknown")).toBeVisible();
  await tool.getByLabel("Answer 2 (JSON)").fill("not JSON");
  await expect(tool.getByText("price · Conflict — needs review")).toHaveCount(0);
  await tool.getByRole("button",{name:"Check locally"}).click();
  await expect(tool.getByRole("alert")).toContainText("Answer 2: Answer is not strict JSON.");
  await tool.getByLabel("Answer 2 (JSON)").fill(answer("20"));
  await tool.getByRole("button",{name:"Check locally"}).click();
  await expect(tool.getByText("price · Agreement (unverified)")).toBeVisible();
  await tool.getByRole("button",{name:"Clear"}).click();
  await expect(tool.getByLabel("Answer 1 (JSON)")).toHaveValue("");
  await expect(tool.getByRole("status")).toHaveCount(0);
  expect(calls).toEqual([]);
});
