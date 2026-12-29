import { test, expect } from "@playwright/test";

test("AI hub explains the available paths in the initial document", async ({ request }) => {
  const cases = [
    ["en", "Choose the AI tool for your task", "Before you confirm a paid run"],
    ["ru", "Выберите инструмент ИИ для своей задачи", "Перед подтверждением платного запуска"],
    ["uk", "Оберіть інструмент ШІ для своєї задачі", "Перед підтвердженням платного запуску"],
    ["de", "Das passende KI-Werkzeug für Ihre Aufgabe", "Vor der Bestätigung einer kostenpflichtigen Ausführung"],
    ["zh-Hant", "選擇適合任務的 AI 工具", "確認付費執行之前"],
  ] as const;
  for (const [lang, heading, check] of cases) {
    const response = await request.get("/ai", { headers: { Cookie: "ancap-lang=" + lang } });
    expect(response.status(), lang).toBe(200);
    const html = await response.text();
    const main = html.split("<main")[1]?.split("</main>")[0] ?? "";
    expect(main, lang).toContain(heading);
    expect(main, lang).toContain(check);
    for (const path of ["/ai/models", "/ai/reports", "/ai/workflows", "/ai/studio", "/computer-help", "/connect-earn", "/proof-center", "/pricing"]) {
      expect(main, lang + path).toContain('href="' + path + '"');
    }
    expect(main.match(/id="hub-option-[0-5]"/g)).toHaveLength(6);
    expect(html.split("</head>")[0]).toContain('rel="canonical" href="https://ancap.cloud/ai"');
  }
});

test("creator page distinguishes product drafts and real completed payouts", async ({ request }) => {
  const response = await request.get("/creators");
  expect(response.status()).toBe(200);
  const html = await response.text();
  const main = html.split("<main")[1]?.split("</main>")[0] ?? "";
  expect(main).toContain("Prepare a workflow that a buyer can evaluate");
  expect(main).toContain("A draft alone is not a published offer.");
  expect(main).toContain("not confirmed cash income");
  expect(main).toContain("not an executed report or a promise of demand.");
  expect(main).toContain('href="/dashboard/seller/earnings"');
  expect(main).toContain('href="/proof-center"');
  expect(html.split("</head>")[0]).toContain('rel="canonical" href="https://ancap.cloud/creators"');
});
