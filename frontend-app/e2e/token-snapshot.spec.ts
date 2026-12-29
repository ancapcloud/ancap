import { expect, test } from "@playwright/test";

const cors = { "access-control-allow-origin": "*", "access-control-allow-methods": "GET, POST, OPTIONS", "access-control-allow-headers": "content-type" };
const address = "0x" + "1".repeat(40);
const body = (subject: string, chain: string, risk_level: "low" | "medium" | "high" = "high") => ({
  subject, chain, risk_level, score: risk_level === "low" ? 80 : 20,
  is_contract_address: subject.startsWith("0x"), onchain_verified: risk_level === "low",
  token_name: null, token_symbol: null, token_decimals: null, total_supply: null,
  checks: [{ key: "liquidity_proof", label: "Liquidity proof", status: "needs_evidence", note: "Not checked" }],
  disclaimer: "Not financial advice.",
});

test("snapshot binds evidence and report prefill to the current token and chain", async ({ page }) => {
  let releaseOld!: () => void;
  let receivedOld!: () => void;
  const oldReceived = new Promise<void>(resolve => { receivedOld = resolve; });
  const oldGate = new Promise<void>(resolve => { releaseOld = resolve; });
  let calls = 0;
  const otherPosts: string[] = [];
  await page.route("**/v1/**", async route => {
    const req = route.request();
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    if (new URL(req.url()).pathname.endsWith("/token-snapshot") && req.method() === "POST") {
      const input = req.postDataJSON();
      calls++;
      if (calls === 2) {
        receivedOld();
        await oldGate;
        return route.fulfill({ headers: cors, json: body(input.subject, input.chain, "low") });
      }
      return route.fulfill({ headers: cors, json: body(input.subject, input.chain) });
    }
    if (req.method() === "POST" && /workflow|order|payment|checkout/.test(new URL(req.url()).pathname)) otherPosts.push(new URL(req.url()).pathname);
    return route.fulfill({ headers: cors, status: 401, json: {} });
  });
  await page.goto("/token-snapshot");
  const cookie = page.getByRole("button", { name: "Necessary only", exact: true });
  if (await cookie.isVisible().catch(() => false)) await cookie.click();
  const subject = page.getByLabel("Token / project / contract");
  const chain = page.getByLabel("Chain", { exact: true });
  const run = page.getByRole("button", { name: "Run free snapshot" });
  const report = page.getByRole("link", { name: "Review Token Risk Report Pro" });
  await subject.fill(address);
  await run.click();
  await expect(page.getByText("high risk signal (limited checks)")).toHaveClass(/text-red-200/);
  await expect(page.getByText("Checked input: " + address + " · BSC")).toBeVisible();
  await expect(page.getByText("A low signal does not establish that a token is safe.", { exact: false })).toBeVisible();
  const href = new URL((await report.getAttribute("href"))!, "https://ancap.cloud");
  const prefill = JSON.parse(href.searchParams.get("inputs")!);
  expect(prefill).toMatchObject({
    contract_address: address, project_name: address, chain: "BSC",
    token_symbol: "Unknown — confirm token symbol", liquidity_model: "Unknown — liquidity evidence required",
  });
  expect(href.searchParams.get("unlockFullResult")).toBe("0");
  await run.click();
  await oldReceived;
  await expect(report).toHaveCount(0);
  await chain.fill("Ethereum");
  await subject.fill("Different token");
  await run.click();
  await expect(page.getByText("Checked input: Different token · Ethereum")).toBeVisible();
  const oldFinished = page.waitForResponse(resp => resp.url().endsWith("/token-snapshot") &&
    resp.request().postDataJSON().subject === address);
  releaseOld();
  await (await oldFinished).finished();
  await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
  await expect(page.getByText("Checked input: Different token · Ethereum")).toBeVisible();
  await expect(page.getByText("Contract bytecode found", { exact: false })).toHaveCount(0);
  await expect(report).toHaveAttribute("href", /Different%20token/);
  await subject.fill(address);
  await expect(report).toHaveCount(0);
  await expect(page.getByText("Preliminary check score")).toHaveCount(0);
  expect(calls).toBe(3);
  expect(otherPosts).toEqual([]);
});

test("snapshot rejects mismatched responses and explains evidence limits in initial HTML", async ({ page, request }) => {
  const response = await request.get("/token-snapshot");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("How to interpret a token snapshot");
  expect(html).toContain("Missing evidence is not evidence of safety or fraud.");
  expect(html.split("</head>")[0]).toContain('rel="canonical" href="https://ancap.cloud/token-snapshot"');
  await page.route("**/v1/**", route => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    if (route.request().url().endsWith("/token-snapshot"))
      return route.fulfill({ headers: cors, json: body("Wrong asset", "BSC", "low") });
    return route.fulfill({ headers: cors, status: 401, json: {} });
  });
  await page.goto("/token-snapshot");
  const cookie = page.getByRole("button", { name: "Necessary only", exact: true });
  if (await cookie.isVisible().catch(() => false)) await cookie.click();
  await page.getByLabel("Token / project / contract").fill(address);
  await page.getByRole("button", { name: "Run free snapshot" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "The response does not match" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Review Token Risk Report Pro" })).toHaveCount(0);
});
