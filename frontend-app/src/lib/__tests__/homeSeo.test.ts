import { describe, expect, it } from "vitest";
import { homepageMetadata, homepageTitle } from "../homeSeo";
import { homeChatByLang } from "@/locales/homeChat";
import type { Language } from "@/locales/translations";

const langs: Language[] = ["en", "ru", "uk", "de", "zh-Hant"];
const oldNames = [
  "Ask ANCAP",
  "Спросить ANCAP",
  "Запитати ANCAP",
  "ANCAP fragen",
  "詢問 ANCAP",
  "бесплатный ИИ за счет компании",
  "Free AI funded by the company",
  "бесплатный ИИ",
  "безкоштовний ШІ",
];

describe("public chat name and homepage SEO", () => {
  it("uses the short free-AI name in every chat locale", () => {
    expect(homeChatByLang.ru.dialog).toBe("Бесплатный ИИ");
    expect(homeChatByLang.en.dialog).toBe("Free AI");
    expect(homeChatByLang.uk.dialog).toBe("Безкоштовний ШІ");
    expect(homeChatByLang.de.dialog).toBe("Kostenlose KI");
    expect(homeChatByLang["zh-Hant"].dialog).toBe("免費 AI");
    for (const lang of langs) {
      expect(homeChatByLang[lang].dialog.length).toBeGreaterThan(0);
      expect(oldNames).not.toContain(homeChatByLang[lang].dialog);
      expect(homeChatByLang[lang].signInRequired).toContain("1000");
      expect(homeChatByLang[lang].signedInLimit).toContain("1000");
    }
  });

  it("keeps homepage title, description, Open Graph and canonical aligned per locale", () => {
    for (const lang of langs) {
      const metadata = homepageMetadata(lang);
      const chatName = homeChatByLang[lang].dialog;
      const title = homepageTitle(lang);
      expect(metadata.alternates?.canonical).toBe("/");
      expect(metadata.title).toEqual({ absolute: title });
      expect(title).toContain(chatName);
      expect(title.length).toBeLessThanOrEqual(60);
      expect(title.length).toBeGreaterThanOrEqual(lang === "zh-Hant" ? 25 : 50);
      expect(String(metadata.description).length).toBeLessThanOrEqual(140);
      expect(typeof metadata.description).toBe("string");
      expect(String(metadata.description)).toContain(chatName);
      expect(metadata.openGraph?.title).toBe(title);
      expect(metadata.openGraph?.description).toBe(metadata.description);
      expect(metadata.openGraph?.url).toBe("/");
      expect(metadata.twitter && "title" in metadata.twitter ? metadata.twitter.title : undefined).toBe(title);
      expect(metadata.twitter && "description" in metadata.twitter ? metadata.twitter.description : undefined).toBe(metadata.description);
      for (const oldName of oldNames) {
        expect(title).not.toContain(oldName);
        expect(String(metadata.description)).not.toContain(oldName);
      }
      const repeats = String(metadata.description).split(chatName).length - 1;
      expect(repeats).toBe(1);
    }
  });
});
