import { expect, test } from "@playwright/test";

test("guest can open computer help and see the free install path", async ({ page }) => {
  await page.route("**/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (path.endsWith("/computer-help/catalog")) {
      return route.fulfill({
        json: {
          title: "Computer and server help",
          free: true,
          price_eur: "0.00",
          charge_acp: "0.00",
          accounting_rate: "1 EUR = 100 ACP",
          earn: {
            connect_path: "/computer-help",
            register_endpoint: "/v1/compute/nodes",
            ff_compute_orders: false,
            ff_ai_paid_calls: false,
            node_registration_available: true,
            paid_compute_orders_available: false,
            blockers: ["Paid compute orders are off because FF_COMPUTE_ORDERS is false."],
            note: "This page does not invent payouts.",
          },
        },
      });
    }
    return route.fulfill({ json: {} });
  });
  await page.goto("/computer-help");
  const cookies = page.getByRole("button", { name: "Necessary only", exact: true });
  if (await cookies.isVisible().catch(() => false)) await cookies.click();
  await expect(page.getByRole("heading", { name: "Computer and server help" })).toBeVisible();
  await expect(page.getByText("Free: a full ANCAP install")).toBeVisible();
  await expect(page.getByText("1 EUR = 100 ACP")).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in to get the command" })).toHaveAttribute("href", "/login?next=/computer-help");
  await expect(page.getByRole("heading", { name: "Connect this computer and earn from unused capacity" })).toBeVisible();
  await expect(page.getByText("Silence and installing the agent alone are not consent")).toBeVisible();
  await expect(page.getByRole("link", { name: "User Agreement and node reward terms" })).toHaveAttribute("href", "/legal/terms");
  await expect(page.getByText("FF_COMPUTE_ORDERS = false")).toBeVisible();
  await expect(page.getByRole("link", { name: "Connect and earn" })).toHaveAttribute("href", "/connect-earn");
  await expect(page.getByRole("link", { name: "Open computer connection" })).toHaveAttribute("href", "/ai/models");
  await expect(page.getByText("After the agent starts, you can close the window.")).toBeVisible();
  await expect(page.getByText("ancap-master.zip")).toHaveCount(0);
  await expect(page.getByText("ANCAP_NODE_TOKEN")).toHaveCount(0);
});
