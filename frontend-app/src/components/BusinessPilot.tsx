"use client";

import { SupportAnchor } from "./SupportAnchor";
import { useState } from "react";
import { useLanguage } from "./LanguageProvider";

const copy = {
  ru: {
    title: "Как монтажной фирме ответить на заявку о солнечных панелях?",
    demo: "Попробовать без регистрации", sample: "Учебный пример на немецком. Ответы подготовлены заранее, отправки нет.",
    add: "Клиент указал город и месяц", missing: "Уточнить место и срок", ready: "Предложить следующий шаг",
    plan: "Пилот для одной фирмы в Германии. 99 € за 30 дней включают импорт до 50 текстовых писем и уведомления в Telegram. Продление вручную.",
    request: "Запросить пилот", desk: "Открыть кабинет (DE)",
    model: "Повторная покупка пилота", count: "Сколько из 10 условных фирм купят ещё 30 дней?",
    gross: "Платежи за следующий период до расходов и возвратов",
    note: "Сценарий. Продажи не подтверждены. В пилоте измеряем время до согласования ответа, долю повторных покупок и расходы на фирму."
  },
  "zh-Hant": {
    title: "太陽能安裝公司如何回覆詢價？",
    demo: "免註冊試用", sample: "德文範例使用預設回覆，不會寄出郵件。",
    add: "客戶已提供城市和月份", missing: "詢問地點與時間", ready: "建議下一步",
    plan: "限一家德國企業試用。每 30 天 99 歐元，可匯入最多 50 封純文字郵件，並收到 Telegram 通知。需手動續購。",
    request: "申請試用", desk: "開啟收件匣（德文）",
    model: "再次購買", count: "假設有 10 家企業，其中幾家會再購買 30 天？",
    gross: "下期收款總額，尚未扣除成本與退款",
    note: "僅為試算，銷售尚未核實。試點將追蹤回覆核准時間、續購率及每家企業的成本。"
  },
  en: {
    title: "How would a solar installer reply to a quote request?",
    demo: "Try without signing up", sample: "German example with preset replies. Nothing is sent.",
    add: "Customer included the city and month", missing: "Ask where and when", ready: "Suggest the next step",
    plan: "Pilot for one German firm. €99 covers 30 days of imports for up to 50 plain-text emails and Telegram alerts. Manual renewal.",
    request: "Request a pilot", desk: "Open inbox (DE)",
    model: "Repeat purchases", count: "How many of 10 hypothetical firms buy another 30 days?",
    gross: "Next period payments before costs and refunds",
    note: "Illustration only. Sales are unverified. The pilot tracks time to reply approval, repeat purchase rate and cost per firm."
  },
  de: {
    title: "Wie antwortet ein Fachbetrieb auf eine Solaranfrage?",
    demo: "Ohne Anmeldung testen", sample: "Beispiel mit vorgefertigten Antworten. Kein Versand.",
    add: "Der Kunde nennt Ort und Monat", missing: "Ort und Zeitraum erfragen", ready: "Nächsten Schritt vorschlagen",
    plan: "Pilot für einen Betrieb in Deutschland. 99 € für 30 Tage mit Import von bis zu 50 Text-E-Mails und Telegram-Hinweisen. Manuelle Verlängerung.",
    request: "Pilot anfragen", desk: "Posteingang öffnen",
    model: "Erneute Buchungen", count: "Wie viele von 10 fiktiven Betrieben buchen weitere 30 Tage?",
    gross: "Zahlungen im Folgezeitraum vor Kosten und Erstattungen",
    note: "Rechenbeispiel. Verkäufe sind nicht bestätigt. Wir messen die Zeit bis zur Freigabe, die Wiederbuchungsquote und die Kosten pro Betrieb."
  },
  uk: {
    title: "Як монтажній фірмі відповісти на запит про сонячні панелі?",
    demo: "Спробувати без реєстрації", sample: "Приклад німецькою з готовими відповідями. Нічого не надсилається.",
    add: "Клієнт вказав місто й місяць", missing: "Запитати про місце й термін", ready: "Запропонувати наступний крок",
    plan: "Пілот для однієї фірми в Німеччині. 99 € за 30 днів включають імпорт до 50 текстових листів і сповіщення в Telegram. Продовження вручну.",
    request: "Запросити пілот", desk: "Відкрити кабінет (DE)",
    model: "Повторні покупки", count: "Скільки з 10 умовних фірм придбають ще 30 днів?",
    gross: "Платежі за наступний період до витрат і повернень",
    note: "Приклад розрахунку. Продажі не підтверджені. Вимірюємо час до погодження відповіді, частку повторних покупок і витрати на фірму."
  }
};

export function BusinessPilot({ investor = false }: { investor?: boolean }) {
  const { lang } = useLanguage();
  const c = copy[lang];
  const [complete, setComplete] = useState(false);
  const [renewals, setRenewals] = useState(3);
  return <section className="my-5 rounded-2xl border border-teal-500/40 bg-teal-500/5 p-5 leading-relaxed sm:p-7">
    <p className="text-xs font-bold tracking-widest">ANCAP BUSINESS · DE</p>
    <h2 className="my-2 text-xl font-semibold">{investor ? c.model : c.title}</h2>
    {investor && <p>{c.title}</p>}
    <p className="max-w-3xl text-sm">{c.plan}</p>
    {investor && <div className="my-5 rounded-xl bg-[var(--bg)] p-4">
      <label className="block font-medium">{c.count}
        <input className="mt-3 block w-full max-w-md accent-teal-600" type="range" min="0" max="10"
          value={renewals} onChange={event => setRenewals(event.currentTarget.valueAsNumber)} />
      </label>
      <output className="my-2 block text-2xl font-semibold tabular-nums">{renewals} × 99 € = {renewals * 99} €</output>
      <p>{c.gross}</p>
      <p className="mt-2 text-sm">{c.note}</p>
    </div>}
    <details className="mt-4">
      <summary className="cursor-pointer font-semibold underline underline-offset-4">{c.demo}</summary>
      <p className="my-3 text-sm">{c.sample}</p>
      <label className="cursor-pointer"><input type="checkbox" className="mr-2 accent-teal-600"
        checked={complete} onChange={event => setComplete(event.currentTarget.checked)} />{c.add}</label>
      <div aria-live="polite" className="mt-3 grid gap-3 md:grid-cols-2">
        <blockquote lang="de" className="rounded-xl bg-[var(--bg)] p-4">Guten Tag, wir möchten {complete && "im Mai in Bonn "}eine Solaranlage installieren lassen. Können Sie uns ein Angebot machen?</blockquote>
        <div className="rounded-xl border-l-4 border-teal-500 bg-[var(--bg)] p-4">
          <strong>{complete ? c.ready : c.missing}</strong>
          <p lang="de">Vielen Dank für Ihre Anfrage! {complete
            ? "Für Ihr Vorhaben in Bonn im Mai würden wir gerne einen Besichtigungstermin abstimmen. Wann passt es Ihnen?"
            : "In welchem Ort und in welchem Zeitraum planen Sie die Installation?"}</p>
        </div>
      </div>
      <a className="mt-4 inline-block underline" href="/business/anfragen">{c.desk}</a>
    </details>
    <SupportAnchor className="mt-4 inline-block rounded-xl bg-teal-800 px-4 py-2 font-semibold text-white"
      href="mailto:support@ancap.cloud?subject=ANCAP%20Business%20Pilot">{c.request} →</SupportAnchor>
  </section>;
}
