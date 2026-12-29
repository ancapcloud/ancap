import { expect, test } from "@playwright/test";

test("project catalog explains demo limits before the API loads", async ({ request }) => {
  const cases = [
    ["en", "How to read a project brief", "not a delivered result"],
    ["ru", "Как читать описание проекта", "не являются выполненной работой"],
    ["uk", "Як читати опис проєкту", "не є виконаною роботою"],
    ["de", "So lesen Sie eine Projektbeschreibung", "keine erbrachte Leistung"],
    ["zh-Hant", "如何閱讀專案說明", "不是已交付的成果"],
  ];
  for (const [lang, heading, limits] of cases) {
    const response = await request.get("/economy", {headers: {Cookie:"ancap-lang="+lang}});
    expect(response.status(), lang).toBe(200);
    const html = await response.text();
    const main = html.split("<main")[1]?.split("</main>")[0] ?? "";
    expect(main, lang).toContain(heading);
    expect(main, lang).toContain(limits);
    for (const href of ["/economy/starlink-install-intake","/ai/workflows","/creators"]) {
      expect(main, lang).toContain('href="'+href+'"');
    }
    expect(html.split("</head>")[0]).toContain('rel="canonical" href="https://ancap.cloud/economy"');
  }
  expect((await request.get("/economy/starlink-install-intake")).status()).toBe(200);
});

test("quest guide describes a free local preview and no participant rewards", async ({ page, request }) => {
  const res = await request.get("/quests");
  const html = await res.text();
  expect(res.status()).toBe(200);
  expect(html.split("</head>")[0]).toContain("No participant payouts.");
  expect(html.split("<main")[1]?.split("</main>")[0]).toContain("three fixed feedback prompts");
  const writes:string[] = [];
  await page.route("**/v1/**", route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if(path.endsWith("/quests")&&req.method()!=="GET") writes.push(path);
    if(path.endsWith("/quests/ranking")) return route.fulfill({ json: [] });
    return route.fulfill({status:401, json:{}});
  });
  await page.goto("/quests");
  const cookie = page.getByRole("button",{name:"Necessary only",exact:true});
  if(await cookie.isVisible().catch(()=>false)) await cookie.click();
  await expect(page.getByRole("heading",{name:"How a feedback campaign works"})).toBeVisible();
  await page.getByLabel("Brief").fill("A scheduling tool for a local service company.");
  await page.getByRole("button",{name:/Generate free preview/}).click();
  await expect(page.getByRole("heading",{name:/Review the template/})).toBeVisible();
  await expect(page.getByText("Summarize the project and identify its audience.")).toBeVisible();
  await expect(page.getByRole("link",{name:/Download your brief/})).toHaveAttribute("download","quest-brief.txt");
  await expect(page.getByRole("button",{name:/Launch ·/})).toBeDisabled();
  await page.getByRole("button",{name:"Deutsch",exact:true}).click();
  await expect(page.getByRole("heading",{name:"So funktioniert eine Feedback-Kampagne"})).toBeVisible();
  expect(writes).toEqual([]);
});
