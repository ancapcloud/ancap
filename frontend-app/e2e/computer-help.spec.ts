import { expect, test } from "@playwright/test";

test("guest can open computer help and see the 1 EUR price", async ({ page }) => {
  await page.route("**/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (path.endsWith("/computer-help/catalog")) {
      return route.fulfill({
        json: {
          title: "Computer and server help",
          price_eur: "1.00",
          charge_acp: "100.00",
          accounting_rate: "1 EUR = 100 ACP",
        },
      });
    }
    return route.fulfill({ json: {} });
  });
  await page.goto("/computer-help");
  const cookies = page.getByRole("button", { name: "Necessary only", exact: true });
  if (await cookies.isVisible().catch(() => false)) await cookies.click();
  await expect(page.getByRole("heading", { name: "Computer and server help" })).toBeVisible();
  await expect(page.getByText("1 EUR = 100 ACP")).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in to pay" })).toHaveAttribute("href", "/login?next=/computer-help");
});
