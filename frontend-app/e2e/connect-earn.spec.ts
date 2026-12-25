import { expect, test } from "@playwright/test";

test("guest can open connect-earn and see honest rates", async ({ page }) => {
  await page.route("**/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (path.endsWith("/connect-earn") || path.endsWith("/connect-earn/")) {
      return route.fulfill({
        json: {
          accounting_rate: "1 EUR = 100 ACP",
          compute_owner_percent: 95,
          compute_fee_percent: 5,
          public_chat_free: true,
          computer_help_free: true,
          presence_pays_acp: false,
          reserve_wait_pays_acp: false,
          income_guaranteed: false,
        },
      });
    }
    if (path.endsWith("/ai-models")) return route.fulfill({ json: [] });
    return route.fulfill({ json: {} });
  });
  await page.goto("/connect-earn");
  const cookies = page.getByRole("button", { name: "Necessary only", exact: true });
  if (await cookies.isVisible().catch(() => false)) await cookies.click();
  await expect(page.getByRole("heading", { name: "Connect a computer and earn ACP" })).toBeVisible();
  await expect(page.getByText("1 EUR = 100 ACP")).toBeVisible();
  await expect(page.getByText("95%")).toBeVisible();
  await expect(page.getByText("Public chat stays free")).toBeVisible();
  await expect(page.getByText("Being online does not pay ACP")).toBeVisible();
  await expect(page.getByText("does not promise a monthly income")).toBeVisible();
  await expect(page.getByRole("main").getByRole("link", { name: "User Agreement" })).toHaveAttribute("href", "/legal/terms");
  await expect(page.getByRole("main").getByRole("link", { name: "Node reward terms" })).toHaveAttribute("href", "/legal/terms");
  await expect(page.getByRole("link", { name: "Sign in to get the setup command" })).toHaveAttribute("href", "/login?next=/connect-earn");
  await expect(page.getByText("Estimated reward")).toHaveCount(0);
});
