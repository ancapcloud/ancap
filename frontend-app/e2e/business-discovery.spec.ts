import { expect, test } from "@playwright/test";

test("visitor can compare sample replies without an account", async ({ page }) => {
  await page.goto("/");
  const pilot = page.locator("section").filter({ has: page.getByText("ANCAP BUSINESS · DE", { exact: true }) }).last();
  await pilot.locator("summary").click();
  await expect(pilot.locator("blockquote")).not.toContainText("Bonn");
  await pilot.getByRole("checkbox").check();
  await expect(pilot.locator("p[lang=de]")).toContainText("Besichtigungstermin");
  await pilot.getByRole("checkbox").uncheck();
  await expect(pilot.locator("p[lang=de]")).toContainText("Zeitraum");
  await expect(pilot.locator("a[href^='mailto:']")).toHaveAttribute("href", /support@ancap.cloud/);
});

test("investor scenario covers zero and full renewal", async ({ page }) => {
  await page.goto("/investors");
  const pilot = page.locator("section").filter({ has: page.getByText("ANCAP BUSINESS · DE", { exact: true }) }).last();
  await pilot.getByRole("slider").press("Home");
  await expect(pilot.locator("output")).toHaveText("0 × 99 € = 0 €");
  await pilot.getByRole("slider").press("End");
  await expect(pilot.locator("output")).toHaveText("10 × 99 € = 990 €");
});
