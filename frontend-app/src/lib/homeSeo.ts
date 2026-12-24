import type { Metadata } from "next";
import { homeChatByLang } from "@/locales/homeChat";
import { homeFirstRunByLang } from "@/locales/homeFirstRun";
import type { Language } from "@/locales/translations";

const HOME_LEAD: Record<Language, string> = {
  en: "Turn a task into a finished AI result. Choose a workflow, review the quote and receive a structured result with an execution receipt.",
  ru: homeFirstRunByLang.ru.lead,
  uk: homeFirstRunByLang.uk.lead,
  de: homeFirstRunByLang.de.lead,
  "zh-Hant": homeFirstRunByLang["zh-Hant"].lead,
};

const OG_LOCALE: Record<Language, string> = {
  en: "en_US",
  ru: "ru_RU",
  uk: "uk_UA",
  de: "de_DE",
  "zh-Hant": "zh_TW",
};

const CHAT_SENTENCE: Record<Language, string> = {
  en: "Free AI answers on the homepage.",
  ru: "На главной странице отвечает чат «Бесплатный ИИ».",
  uk: "На головній сторінці відповідає чат «Безкоштовний ШІ».",
  de: "Kostenlose KI antwortet auf der Startseite.",
  "zh-Hant": "免費 AI 可在首頁使用。",
};

export function homepageChatName(lang: Language): string {
  return homeChatByLang[lang].dialog;
}

export function homepageTitle(lang: Language): string {
  return `${homepageChatName(lang)} — ANCAP`;
}

export function homepageMetadata(lang: Language): Metadata {
  const title = homepageTitle(lang);
  const description = `${HOME_LEAD[lang]} ${CHAT_SENTENCE[lang]}`;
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
