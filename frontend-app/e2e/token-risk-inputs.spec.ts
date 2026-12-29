import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/v1/**", route => {
    if (new URL(route.request().url()).pathname.endsWith("/workflow-store/runs")) expect(route.request().method()).not.toBe("POST");
    return route.fulfill({ status: 401, json: { detail: "Sign in" } });
  });
});

for (const slug of ["token-risk-report", "token-risk-report-pro"]) {
  test(`${slug} starts without invented inputs and round trips explicit edits`, async ({ page }) => {
    await page.goto(`/ai/run/${slug}`);
    await page.getByRole("button", { name: "Necessary only", exact: true }).click();
    await expect(page.getByText("Leave unknown fields blank", { exact: false })).toBeVisible();
    for (const name of ["Token type", "Chain / network", "Liquidity model", "Geography"]) {
      await expect(page.getByLabel(name, { exact: true })).toHaveValue("");
    }
    const input = page.getByRole("textbox", { name: "Inputs JSON", exact: true });
    await expect(input).toHaveValue("{}");
    await page.getByLabel("Contract address", { exact: true }).fill("sample-address");
    await page.getByLabel("Token reference (optional)", { exact: true }).fill("sample-reference");
    await expect(input).toHaveValue(JSON.stringify({ contract_address: "sample-address", token: "sample-reference" }, null, 2));
    await page.getByRole("button", { name: "Switch to raw JSON", exact: true }).click();
    const values = { chain: "ExampleNet", contract_address: "sample-address", competitors: ["A", "B", "A"] };
    await input.fill(JSON.stringify(values));
    await page.getByRole("button", { name: "Switch to structured form", exact: true }).click();
    await expect(page.getByLabel("Competitors / peers (one per line)", { exact: true })).toHaveValue("A\nB\nA");
    await expect(input).toHaveValue(JSON.stringify(values, null, 2));
  });
}

test("Pro snapshot prefill preserves actual address and unknown fields without opting into full unlock", async ({ page }) => {
  const values = { project_name: "Example", token_symbol: "Unknown — confirm token symbol", chain: "ExampleNet",
    token_type: "Unknown — confirm token type", liquidity_model: "Unknown — liquidity evidence required", contract_address: "sample-address" };
  await page.goto(`/ai/run/token-risk-report-pro?prefill=1&inputs=${encodeURIComponent(JSON.stringify(values))}&paymentCurrency=ACP&unlockFullResult=0`);
  await page.getByRole("button", { name: "Necessary only", exact: true }).click();
  await expect(page.getByLabel("Contract address", { exact: true })).toHaveValue("sample-address");
  await expect(page.getByLabel("Token type", { exact: true })).toHaveValue(values.token_type);
  await expect(page.getByRole("checkbox", { name: /unlock full result/i })).not.toBeChecked();
  const input = page.getByRole("textbox", { name: "Inputs JSON", exact: true });
  const actual = JSON.parse(await input.inputValue());
  expect(actual).toEqual(values);
});

test("unrepresentable risk prefill remains intact when structured mode is requested", async ({ page }) => {
  const values = { token: "sample-ref", competitors: ["A\nB"], source_urls: ["https://example.com/evidence"] };
  await page.goto(`/ai/run/token-risk-report?prefill=1&inputs=${encodeURIComponent(JSON.stringify(values))}&unlockFullResult=0`);
  await page.getByRole("button", { name: "Necessary only", exact: true }).click();
  const input = page.getByRole("textbox", { name: "Inputs JSON", exact: true });
  await expect(input).toHaveValue(JSON.stringify(values, null, 2));
  await page.getByRole("button", { name: "Switch to structured form", exact: true }).click();
  await expect(page.getByText("Stay in JSON mode to keep your input.", { exact: false })).toBeVisible();
  await expect(input).toHaveValue(JSON.stringify(values, null, 2));
  await expect(page.getByLabel("Project name", { exact: true })).toHaveCount(0);
  await input.fill('{"token":');
  await page.getByRole("button", { name: "Switch to structured form", exact: true }).click();
  await expect(input).toHaveValue('{"token":');
});

test("malformed risk prefill stays in JSON for correction", async ({ page }) => {
  const malformed = '{"token":';
  await page.goto(`/ai/run/token-risk-report?prefill=1&inputs=${encodeURIComponent(malformed)}&unlockFullResult=0`);
  await page.getByRole("button", { name: "Necessary only", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Inputs JSON", exact: true })).toHaveValue(malformed);
  await expect(page.getByRole("checkbox", { name: /unlock full result/i })).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Switch to structured form", exact: true })).toBeVisible();
});
