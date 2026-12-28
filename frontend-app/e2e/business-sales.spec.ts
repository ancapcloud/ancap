import { expect, test } from "@playwright/test";

test("company saves a quote, downloads the PDF and records a manual payment", async ({page}) => {
  await page.addInitScript(() => {
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({necessary:true,analytics:false,marketing:false}));
  });
  let item = {id:"test1234", version:1, message:"Anfrage zur Montage", draft:"", created_at:"2026-12-01T12:00:00Z"};
  await page.route("**/v1/organizations", r => r.fulfill({json:[{id:"one",name:"Testbetrieb",user_role:"owner"}]}));
  await page.route("**/v1/business/one/**", r => {
    const url = r.request().url();
    if (url.endsWith("/save")) {
      const body = r.request().postDataJSON();
      expect(body.version).toBe(item.version);
      expect(body.net_cents).toBe(10050);
      expect(body.tax_bp).toBe(1900);
      item = {...item, ...body, version:item.version+1, paid_at:body.deal_state === "paid" ? item.created_at : null};
      return r.fulfill({json:item});
    }
    if (url.endsWith("/search")) return r.fulfill({json:[item]});
    return r.fulfill({json:{available:false,state:"inactive",imported:0}});
  });
  await page.goto("/business/anfragen");
  await page.getByText("Kontakt & Angebot", {exact:true}).click();
  await page.getByLabel("Kundenname").fill("Musterbetrieb");
  await page.getByRole("textbox",{name:"E-Mail",exact:true}).fill("kunde@example.org");
  await page.getByLabel("Leistung").fill("Montage einer Tür");
  await page.getByLabel("Netto (€)").fill("100.50");
  await page.getByLabel("USt. (%)").fill("19");
  await expect(page.getByText(/Brutto · 119,60/)).toBeVisible();
  await page.getByRole("button",{name:"Angebot speichern"}).click();
  await page.getByText(/Kontakt & Angebot ·/).click();
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button",{name:"Angebot als PDF"}).click(),
  ]);
  expect(file.suggestedFilename()).toBe("Angebot-TEST1234-2.pdf");
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button",{name:"Zahlung vermerken"}).click();
  await expect(page.getByText(/Als bezahlt markiert/)).toBeAttached();
});
