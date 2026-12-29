"use client";

import Link from "next/link";
import { Navigation } from "@/components/Navigation";
import { useLanguage } from "@/components/LanguageProvider";
import { hubGuide } from "./hubGuide";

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
  const guide = hubGuide[lang];
  const links = [
    ["/ai/models", t.models],
    ["/ai/reports", guide.reports],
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
        <h2 className="mt-8 text-xl font-semibold">{guide.heading}</h2>
        <ul className="mt-4 grid gap-3">
          {links.map(([href, label], index) => (
            <li key={href}>
              <Link className="block rounded-2xl border border-[var(--border)] bg-[var(--card)] px-5 py-4 font-semibold" href={href} aria-label={label} aria-describedby={`hub-option-${index}`}>
                <span className="block">{label}</span>
                <span id={`hub-option-${index}`} className="mt-2 block text-sm font-normal leading-6 text-[var(--text-muted)]">{guide.descriptions[index]}</span>
              </Link>
            </li>
          ))}
        </ul>
        <section className="mt-8 space-y-3 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
          <h2 className="text-xl font-semibold">{guide.checkTitle}</h2>
          <p className="text-sm leading-7 text-[var(--text-muted)]">{guide.checkBody}</p>
          <div className="flex flex-wrap gap-4 text-sm underline">
            <Link href="/proof-center">{guide.proof}</Link>
            <Link href="/pricing">{guide.pricing}</Link>
          </div>
        </section>
      </main>
    </div>
  );
}
