import { expect, test } from "@playwright/test";

test("guest can open connect-earn without the public rate block", async ({ page }) => {
  await page.route("**/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (path.endsWith("/ai-models")) return route.fulfill({ json: [] });
    return route.fulfill({ json: {} });
  });
  await page.goto("/connect-earn");
  const cookies = page.getByRole("button", { name: "Necessary only", exact: true });
  if (await cookies.isVisible().catch(() => false)) await cookies.click();
  await expect(page.getByRole("heading", { name: "Connect a computer and earn ACP" })).toBeVisible();
  await expect(page.getByText("1 EUR = 100 ACP")).toHaveCount(0);
  await expect(page.getByText("A verified compute order pays the node owner 95%")).toHaveCount(0);
  await expect(page.getByText("Public chat stays free")).toHaveCount(0);
  await expect(page.getByText("Being online does not pay ACP")).toHaveCount(0);
  await expect(page.getByText("does not promise a monthly income")).toHaveCount(0);
  await expect(page.getByText("This phone path does not run a local model")).toHaveCount(0);
  await expect(page.getByText("Do not paste the Windows, Linux, or macOS command")).toHaveCount(0);
  await expect(page.getByRole("main").getByRole("link", { name: "User Agreement" })).toHaveCount(0);
  await expect(page.getByRole("main").getByRole("link", { name: "Node reward terms" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Sign in to get the setup command" })).toHaveAttribute("href", "/login?next=/connect-earn");
  await expect(page.getByText("Estimated reward")).toHaveCount(0);
});
