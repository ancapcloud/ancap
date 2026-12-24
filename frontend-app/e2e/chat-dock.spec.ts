import { expect, test } from "@playwright/test";

test.setTimeout(60_000);

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({ necessary: true, analytics: false, marketing: false })));
  await page.route("**/v1/**", route => route.fulfill({ status: 401, json: { detail: "Sign in" } }));
  await page.route("**/home-chat/status", route => route.fulfill({ json: { configured: true } }));
  await page.route("**/home-chat/messages", route => route.fulfill({ json: { reply: "Fixture reply shared between chat surfaces.", model: "test/fixture:free", label: "Fixture model" } }));
});

const chatNameByLang: Array<{ radio: string; name: string; minimize: string }> = [
  { radio: "EN", name: "Free AI", minimize: "Minimize chat" },
  { radio: "RU", name: "Бесплатный ИИ", minimize: "Свернуть чат" },
  { radio: "UK", name: "Безкоштовний ШІ", minimize: "Згорнути чат" },
  { radio: "DE", name: "Kostenlose KI", minimize: "Chat minimieren" },
  { radio: "繁中", name: "免費 AI", minimize: "縮小對話" },
];

test("homepage heading and launcher use the localized chat name", async ({ page }) => {
  await page.goto("/");
  for (const item of chatNameByLang) {
    await page.getByRole("radio", { name: item.radio, exact: true }).click();
    await expect(page.locator("#ask h2")).toHaveText(item.name);
    const launcher = page.getByRole("button", { name: item.name, exact: true });
    await expect(launcher).toBeVisible();
    await launcher.click();
    await expect(page.getByTestId("dock-chat").locator("h2")).toHaveText(item.name);
    await page.getByRole("button", { name: item.minimize, exact: true }).click();
    await expect(page.getByTestId("dock-chat")).toHaveCount(0);
  }
});

test("dock is available away from home and loads status only on open", async ({ page }) => {
  let statusCalls = 0;
  await page.route("**/home-chat/status", route => { statusCalls += 1; return route.fulfill({ json: { configured: true } }); });
  await page.goto("/projects");
  const launcher = page.getByRole("button", { name: "Free AI", exact: true });
  await expect(launcher).toHaveAttribute("aria-expanded", "false");
  expect(statusCalls).toBe(0);
  await launcher.click();
  await expect(page.getByTestId("dock-chat-input")).toBeEnabled();
  expect(statusCalls).toBe(1);
  await page.getByTestId("dock-chat-input").fill("A draft to keep");
  await page.getByRole("button", { name: "Minimize chat", exact: true }).click();
  await expect(launcher).toBeFocused();
  await launcher.click();
  await expect(page.getByTestId("dock-chat-input")).toHaveValue("A draft to keep");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("dock-chat")).toHaveCount(0);
  expect(statusCalls).toBe(1);
});

test("inline and floating chat share a conversation across navigation", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("home-chat-input").fill("Help me choose a workflow");
  await page.getByTestId("home-chat-send").click();
  await expect(page.locator("#ask")).toContainText("Fixture reply shared between chat surfaces.");
  await page.getByRole("button", { name: "Free AI", exact: true }).click();
  const dock = page.getByTestId("dock-chat");
  await expect(dock).toContainText("Help me choose a workflow");
  await expect(dock).toContainText("Fixture reply shared between chat surfaces.");
  await dock.getByRole("link", { name: "Workflows", exact: true }).click();
  await expect(page).toHaveURL(/\/ai\/workflows$/);
  await expect(dock).toContainText("Fixture reply shared between chat surfaces.");
  await dock.getByRole("button", { name: "New chat", exact: true }).click();
  await expect(dock).not.toContainText("Fixture reply shared between chat surfaces.");
});

test("launcher stays clickable while the cookie banner is visible", async ({ page }) => {
  await page.addInitScript(() => localStorage.removeItem("ancap_cookie_consent_v1"));
  await page.goto("/projects");
  await expect(page.getByRole("button", { name: "Necessary only", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Free AI", exact: true }).click();
  await expect(page.getByTestId("dock-chat-input")).toBeEnabled();
});

test("failed send keeps the visitor message in the thread", async ({ page }) => {
  await page.route("**/home-chat/messages", route => route.fulfill({ status: 502, json: { detail: { code: "UPSTREAM" } } }));
  await page.goto("/projects");
  await page.getByRole("button", { name: "Free AI", exact: true }).click();
  await page.getByTestId("dock-chat-input").fill("Keep this question");
  await page.getByTestId("dock-chat-send").click();
  await expect(page.getByTestId("dock-chat")).toContainText("Keep this question");
  await expect(page.getByTestId("dock-chat")).toContainText("The reply did not come through. Try again.");
  await expect(page.getByTestId("dock-chat-input")).toHaveValue("Keep this question");
});

test("dock fits mobile and supports fullscreen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/login");
  await page.getByRole("button", { name: "Free AI", exact: true }).click();
  const dock = page.getByTestId("dock-chat");
  await expect(dock).toBeVisible();
  const rect = await dock.boundingBox();
  expect(rect && rect.x >= 0 && rect.x + rect.width <= 390 && rect.y >= 0 && rect.y + rect.height <= 844).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);
  await page.screenshot({ path: test.info().outputPath("chat-dock-mobile.png") });
  await page.getByTestId("dock-chat-fullscreen").click();
  await expect(dock).toHaveAttribute("aria-modal", "true");
  await page.keyboard.press("Escape");
  await expect(dock).toHaveAttribute("data-fullscreen", "false");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: test.info().outputPath("chat-dock-desktop.png") });
});
