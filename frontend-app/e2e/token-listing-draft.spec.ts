import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/v1/**", route => route.fulfill({ status: 401, json: { detail: "Sign in" } }));
});

test("listing form starts empty and preserves explicitly supplied fields across JSON switches", async ({ page }) => {
  await page.goto("/ai/run/token-listing-pack");
  await page.getByRole("button", { name: "Necessary only", exact: true }).click();
  await expect(page.getByText("Leave unknown fields blank", { exact: false })).toBeVisible();
  await expect(page.getByLabel("Token type", { exact: true })).toHaveValue("");
  await expect(page.getByLabel("Chain / network", { exact: true })).toHaveValue("");
  await expect(page.getByLabel("Liquidity model", { exact: true })).toHaveValue("");
  const input = page.getByRole("textbox", { name: "Inputs JSON", exact: true });
  await expect(input).toHaveValue("{}");
  await page.getByLabel("Project name", { exact: true }).fill("Example");
  await page.getByLabel("Actual token purpose", { exact: true }).fill("Claimed access");
  await expect(input).toHaveValue(JSON.stringify({ project_name: "Example", token_utility: "Claimed access" }, null, 2));
  await page.getByRole("button", { name: "Switch to raw JSON", exact: true }).click();
  await input.fill(JSON.stringify({ project_name: "Example", token_utility: "Edited claim" }));
  await page.getByRole("button", { name: "Switch to structured form", exact: true }).click();
  await expect(page.getByLabel("Actual token purpose", { exact: true })).toHaveValue("Edited claim");
  await expect(input).toHaveValue(JSON.stringify({ project_name: "Example", token_utility: "Edited claim" }, null, 2));
});

test("listing JSON prefill with unfamiliar nested keys stays intact and cannot be silently discarded", async ({ page }) => {
  const values = { project_name: "Example", source_urls: ["https://example.com/evidence"], token: "ref" };
  await page.goto(`/ai/run/token-listing-pack?prefill=1&inputs=${encodeURIComponent(JSON.stringify(values))}&unlockFullResult=0`);
  await page.getByRole("button", { name: "Necessary only", exact: true }).click();
  const input = page.getByRole("textbox", { name: "Inputs JSON", exact: true });
  await expect(input).toHaveValue(JSON.stringify(values, null, 2));
  await expect(page.getByRole("button", { name: "Switch to structured form", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Switch to structured form", exact: true }).click();
  await expect(page.getByText("Stay in JSON mode to keep your input.", { exact: false })).toBeVisible();
  await expect(input).toHaveValue(JSON.stringify(values, null, 2));
  await expect(page.getByLabel("Project name", { exact: true })).toHaveCount(0);
});

test("valid listing prefill preserves the buyer's actual claims and leaves missing fields blank", async ({ page }) => {
  const values = { project_name: "Example", contract_address: "sample-address", project_overview: "Claimed scheduling service" };
  await page.goto(`/ai/run/token-listing-pack?prefill=1&inputs=${encodeURIComponent(JSON.stringify(values))}&unlockFullResult=0`);
  await page.getByRole("button", { name: "Necessary only", exact: true }).click();
  await expect(page.getByLabel("Project name", { exact: true })).toHaveValue("Example");
  await expect(page.getByLabel("Contract address", { exact: true })).toHaveValue("sample-address");
  await expect(page.getByLabel("Project description", { exact: true })).toHaveValue("Claimed scheduling service");
  await expect(page.getByLabel("Actual token purpose", { exact: true })).toHaveValue("");
  await expect(page.getByLabel("Chain / network", { exact: true })).toHaveValue("");
  await expect(page.getByRole("textbox", { name: "Inputs JSON", exact: true })).toHaveValue(JSON.stringify(values, null, 2));
});
