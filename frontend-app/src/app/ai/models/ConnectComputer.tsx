"use client";

import Link from "next/link";
import { useLanguage } from "@/components/LanguageProvider";

const copy = {
  ru: {
    title: "Как подключить компьютер",
    lead: "Основной путь — одна команда на /computer-help. Она ставит недостающие части, а узел регистрируется только после записанного согласия. Токен остаётся только на этом компьютере.",
    help: "Получить бесплатную команду",
    earn: "Подключить и заработать",
    archive: "Старый путь с архивом",
    archiveLead: "Если нужна ручная установка, можно скачать архив. Это запасной способ, не единственный.",
    zip: "Скачать ancap-master.zip",
  },
  en: {
    title: "How to connect a computer",
    lead: "The main path is one command on /computer-help. It installs missing parts. The node registers only after recorded consent. The token stays only on that computer.",
    help: "Get the free install command",
    earn: "Connect and earn",
    archive: "Older archive path",
    archiveLead: "If you need a manual install, you can still download the archive. That is a fallback, not the only way.",
    zip: "Download ancap-master.zip",
  },
  uk: {
    title: "Як підключити комп’ютер",
    lead: "Основний шлях — одна команда на /computer-help. Вона ставить відсутні частини, а вузол реєструється лише після записаної згоди. Токен лишається лише на цьому комп’ютері.",
    help: "Отримати безкоштовну команду",
    earn: "Підключити і заробити",
    archive: "Старий шлях з архівом",
    archiveLead: "Якщо потрібне ручне встановлення, архів і далі можна завантажити. Це запасний спосіб, не єдиний.",
    zip: "Завантажити ancap-master.zip",
  },
  de: {
    title: "Computer verbinden",
    lead: "Der Hauptweg ist ein Befehl auf /computer-help. Er installiert fehlende Teile. Der Knoten registriert sich erst nach aufgezeichneter Zustimmung. Das Token bleibt nur auf diesem Computer.",
    help: "Kostenlosen Installationsbefehl holen",
    earn: "Verbinden und verdienen",
    archive: "Älterer Archivweg",
    archiveLead: "Für eine manuelle Installation kann das Archiv weiter geladen werden. Das ist ein Ersatzweg, nicht der einzige Weg.",
    zip: "ancap-master.zip herunterladen",
  },
  "zh-Hant": {
    title: "如何連接電腦",
    lead: "主要方式是 /computer-help 上的一條指令。它會安裝缺少的元件。節點只在記錄同意後註冊。權杖只留在該電腦上。",
    help: "取得免費安裝指令",
    earn: "連接並賺取",
    archive: "舊的封存檔路徑",
    archiveLead: "若需要手動安裝，仍可下載封存檔。這是備用方式，不是唯一方式。",
    zip: "下載 ancap-master.zip",
  },
} as const;

const ZIP = "https://github.com/ancapcloud/ancap/archive/refs/heads/master.zip";

export function ConnectComputer() {
  const { lang } = useLanguage();
  const t = copy[lang];
  return (
    <section className="my-4 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 text-sm">
      <h3 className="text-base font-semibold">{t.title}</h3>
      <p className="mt-2 leading-6 text-[var(--text-muted)]">{t.lead}</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <Link className="rounded-xl bg-emerald-400 px-4 py-2 font-semibold text-slate-950" href="/computer-help">
          {t.help}
        </Link>
        <Link className="rounded-xl border border-[var(--border)] px-4 py-2 font-semibold" href="/connect-earn">
          {t.earn}
        </Link>
      </div>
      <details className="mt-4">
        <summary className="cursor-pointer font-semibold">{t.archive}</summary>
        <p className="mt-2 leading-6 text-[var(--text-muted)]">{t.archiveLead}</p>
        <p className="mt-2">
          <a className="underline" href={ZIP}>{t.zip}</a>
        </p>
      </details>
    </section>
  );
}
