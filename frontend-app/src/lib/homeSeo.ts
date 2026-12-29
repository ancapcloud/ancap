import type { Metadata } from "next";
import { homeChatByLang } from "@/locales/homeChat";
import type { Language } from "@/locales/translations";

const titles: Record<Language, string> = {
  en: "Free AI chat and paid AI workflows for teams | ANCAP",
  ru: "Бесплатный ИИ и платные ИИ-сценарии для команд | ANCAP",
  uk: "Безкоштовний ШІ та платні ШІ-сценарії для команд | ANCAP",
  de: "Kostenlose KI und bezahlte KI-Workflows für Teams | ANCAP",
  "zh-Hant": "免費 AI 對話與團隊付費工作流程｜確認報價、取得成果與執行紀錄 | ANCAP",
};

export const homeFaq: Record<Language, [string, string][]> = {
  en: [["What can I use for free?", "Free AI answers questions on the homepage."], ["How much does a workflow cost?", "Review the quote in euros before confirming a paid run. 1 EUR equals 100 ACP."]],
  ru: [["Что доступно бесплатно?", "Бесплатный ИИ отвечает на вопросы на главной."], ["Сколько стоит запуск?", "Цена в евро видна до подтверждения платного запуска. 1 евро равен 100 ACP."]],
  uk: [["Що доступно безкоштовно?", "Безкоштовний ШІ відповідає на запитання на головній."], ["Скільки коштує запуск?", "Ціну в євро видно до підтвердження платного запуску. 1 євро дорівнює 100 ACP."]],
  de: [["Was ist kostenlos?", "Kostenlose KI beantwortet Fragen auf der Startseite."], ["Was kostet ein Workflow?", "Sie sehen den Preis in Euro vor der Bestätigung. 1 Euro entspricht 100 ACP."]],
  "zh-Hant": [["哪些功能可免費使用？", "免費 AI 可在首頁回答問題。"], ["執行工作流程需要多少費用？", "確認付費執行前可查看歐元報價。1 歐元等於 100 ACP。"]],
};

const OG_LOCALE: Record<Language, string> = {
  en: "en_US",
  ru: "ru_RU",
  uk: "uk_UA",
  de: "de_DE",
  "zh-Hant": "zh_TW",
};

export function homepageChatName(lang: Language): string {
  return homeChatByLang[lang].dialog;
}

export function homepageTitle(lang: Language): string {
  return titles[lang];
}

export function homepageMetadata(lang: Language): Metadata {
  const title = homepageTitle(lang);
  const description = homeFaq[lang].map(([, answer]) => answer).join(" ");
  const chatName = homepageChatName(lang);
  if (!title.includes(chatName) || !description.includes(chatName)) {
    throw new Error(`Homepage SEO for ${lang} must include the chat name`);
  }

  return {
    title: { absolute: title },
    description,
    alternates: { canonical: "/" },
    openGraph: {
      title,
      description,
      url: "/",
      type: "website",
      locale: OG_LOCALE[lang],
    },
    twitter: {
      card: "summary_large_image",
      title,
      description,
    },
  };
}
