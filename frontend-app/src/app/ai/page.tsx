"use client";

import Link from "next/link";
import { Navigation } from "@/components/Navigation";
import { useLanguage } from "@/components/LanguageProvider";

const copy = {
  en: {
    title: "ANCAP AI",
    lead: "Buy model answers and workflows, or connect a computer. Public chat and computer help stay free. 1 EUR = 100 ACP.",
    models: "AI Marketplace",
    workflows: "Workflows",
    studio: "Studio",
    help: "Computer help",
    earn: "Connect and earn",
  },
  ru: {
    title: "ANCAP AI",
    lead: "Покупайте ответы моделей и workflow или подключите компьютер. Публичный чат и помощь с компьютером бесплатны. 1 EUR = 100 ACP.",
    models: "Маркетплейс AI",
    workflows: "Workflows",
    studio: "Studio",
    help: "Помощь с компьютером",
    earn: "Подключить и заработать",
  },
  uk: {
    title: "ANCAP AI",
    lead: "Купуйте відповіді моделей і workflow або підключіть комп’ютер. Публічний чат і допомога з комп’ютером безкоштовні. 1 EUR = 100 ACP.",
    models: "Маркетплейс AI",
    workflows: "Workflows",
    studio: "Studio",
    help: "Допомога з комп’ютером",
    earn: "Підключити і заробити",
  },
  de: {
    title: "ANCAP AI",
    lead: "Modellantworten und Workflows kaufen oder einen Computer verbinden. Öffentlicher Chat und Computerhilfe bleiben kostenlos. 1 EUR = 100 ACP.",
    models: "KI-Marktplatz",
    workflows: "Workflows",
    studio: "Studio",
    help: "Computerhilfe",
    earn: "Verbinden und verdienen",
  },
  "zh-Hant": {
    title: "ANCAP AI",
    lead: "購買模型回答與工作流程，或連接電腦。公開對話與電腦協助維持免費。1 EUR = 100 ACP。",
    models: "AI 市集",
    workflows: "工作流程",
    studio: "Studio",
    help: "電腦協助",
    earn: "連接並賺取",
  },
} as const;

export default function AiHubPage() {
  const { lang } = useLanguage();
  const t = copy[lang];
  const links = [
    ["/ai/models", t.models],
    ["/ai/reports", lang === "ru" ? "Отчёты для бизнеса · Качество и продажи" : "Business reports · Quality & Sales"],
    ["/ai/workflows", t.workflows],
    ["/ai/studio", t.studio],
    ["/computer-help", t.help],
    ["/connect-earn", t.earn],
  ] as const;
  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <Navigation />
      <main className="mx-auto max-w-3xl px-4 py-10">
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">{t.title}</h1>
        <p className="mt-3 text-sm leading-7 text-[var(--text-muted)]">{t.lead}</p>
        <ul className="mt-8 grid gap-3">
          {links.map(([href, label]) => (
            <li key={href}>
              <Link className="block rounded-2xl border border-[var(--border)] bg-[var(--card)] px-5 py-4 font-semibold" href={href}>
                {label}
              </Link>
            </li>
          ))}
        </ul>
      </main>
    </div>
  );
}
