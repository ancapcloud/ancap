import { expect, test } from "@playwright/test";

test("German dictation requires review before insertion and never submits automatically", async ({ page }) => {
  let submissions = 0;
  await page.addInitScript(() => {
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({ necessary: true, analytics: false, marketing: false }));
    let attempt = 0;
    Object.defineProperty(window, "SpeechRecognition", { value: class {
      lang = "";
      onresult!: (event: unknown) => void;
      onerror!: (event: unknown) => void;
      onend!: () => void;
      start() {
        if (this.lang !== "de-DE") throw new Error("Wrong locale");
        attempt++;
        if (attempt === 1) this.onresult({ results: [[{ transcript: "In Bonn" }]] });
        if (attempt === 2) this.onerror({ error: "not-allowed" });
      }
      abort() {
        this.onend();
        this.onresult({ results: [[{ transcript: "Verspätet" }]] });
      }
    } });
  });
  await page.route("**/v1/organizations", route => route.fulfill({
    json: [{ id: "one", name: "Testbetrieb", user_role: "owner" }],
  }));
  await page.route("**/business/one/inquiries**", route => {
    if (route.request().url().endsWith("/inquiries")) submissions++;
    return route.fulfill({ json: [] });
  });
  await page.goto("/business/anfragen");
  const click = (name: string) => page.getByRole("button", { name, exact: true }).click();
  const message = page.getByLabel("Neue Anfrage");
  await message.fill("Heizung defekt");
  await click("Anfrage diktieren");
  await click("Mikrofon starten");
  const preview = page.getByLabel("Vorschau", { exact: true });
  await expect(preview).toHaveValue("In Bonn");
  await preview.fill("x".repeat(4000));
  await expect(page.getByRole("button", { name: "Text übernehmen" })).toBeDisabled();
  await preview.fill("In Berlin");
  await click("Text übernehmen");
  await expect(message).toHaveValue("Heizung defekt\nIn Berlin");
  await click("Anfrage diktieren");
  await click("Mikrofon starten");
  await expect(page.getByText(/Mikrofonzugriff verweigert/)).toBeVisible();
  await click("Mikrofon starten");
  await click("Aufnahme abbrechen");
  await expect(preview).toHaveValue("");
  await click("Verwerfen");
  await expect(message).toHaveValue("Heizung defekt\nIn Berlin");
  expect(submissions).toBe(0);
});
