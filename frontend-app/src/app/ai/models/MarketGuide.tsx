"use client";

import Link from "next/link";
import { useLanguage } from "@/components/LanguageProvider";
import { aiMarket } from "@/locales/aiMarket";

const actions = {
  ru: ["Выбрать модель", "Стать продавцом", "Как подключить свой ИИ", "Перейти в Studio", "Войти в ANCAP"],
  en: ["Browse models", "Sell AI access", "How to list your AI", "Open Studio", "Sign in to ANCAP"],
  uk: ["Вибрати модель", "Стати продавцем", "Як підключити свій ШІ", "Відкрити Studio", "Увійти в ANCAP"],
  de: ["Modelle ansehen", "KI anbieten", "Eigene KI verbinden", "Studio öffnen", "Bei ANCAP anmelden"],
  "zh-Hant": ["選擇模型", "成為賣家", "如何連接您的 AI", "開啟 Studio", "登入 ANCAP"],
};

export function MarketBanner({ compact = false }: { compact?: boolean }) {
  const { lang } = useLanguage();
  const copy = aiMarket[lang];
  const [browse, sell] = actions[lang];
  const Title = compact ? "h2" : "h1";
  const path = compact ? "/ai/models" : "";
  return (
    <section className="relative isolate my-5 overflow-hidden rounded-3xl border border-white/10 bg-[#09172c] text-left text-white">
      <svg aria-hidden="true" viewBox="0 0 540 320" className="pointer-events-none absolute right-0 top-1/2 -z-10 w-full -translate-y-1/2 opacity-25 md:w-[52%] md:opacity-100">
        <defs>
          <linearGradient id="wave-market">
            <stop stopColor="#38bdf8" stopOpacity="0"/>
            <stop offset=".38" stopColor="#5eead4"/>
            <stop offset=".75" stopColor="#818cf8"/>
            <stop offset="1" stopColor="#e9d5ff"/>
          </linearGradient>
        </defs>
        {Array.from({ length: 42 }, (_, i) => (
          <path key={i} fill="none" stroke="url(#wave-market)" strokeWidth="1.25"
            d={`M0 ${100+i*3} C150 ${330-i*6} 180 ${-130+i*9} 315 ${140+i*2} S485 ${300-i*9} 560 ${70+i*5}`}/>
        ))}
      </svg>
      <div className={compact ? "p-6 sm:p-9" : "px-6 py-10 sm:p-12"}>
        <Title className={compact ? "text-3xl font-semibold tracking-tight" : "text-4xl font-semibold tracking-tight sm:text-5xl"}>{copy.title}</Title>
        <p className="mt-4 max-w-md text-base leading-7 text-slate-200 md:w-1/2">
          {lang==="ru" ? "Закажите ответ модели, соберите Workflow или подключите свой ИИ и получайте ACP за выполненные запросы." : lang==="en" ? "Order a model response, build a workflow or earn ACP by connecting your own AI." : copy.intro}
        </p>
        <div className="mt-6 flex flex-wrap gap-3 text-sm font-semibold">
          <Link className="rounded-xl bg-teal-200 px-5 py-3 !text-slate-950 hover:bg-teal-100" href={path || "#catalog"}>{browse} ↗</Link>
          <Link className="rounded-xl bg-white px-5 py-3 !text-slate-950 hover:bg-slate-100" href={path+"#compute"}>{lang==="ru"?"Подключить компьютер":lang==="de"?"Computer verbinden":lang==="uk"?"Підключити комп’ютер":lang==="zh-Hant"?"連接電腦":"Connect a computer"}</Link>
          <Link className="rounded-xl border border-slate-400 px-5 py-3 !text-white hover:bg-white/10" href={path+"#seller"}>{sell}</Link>
          {!compact && <a className="px-2 py-3 text-slate-100 underline underline-offset-4" href="#recipes">Workflow ↓</a>}
        </div>
      </div>
    </section>
  );
}

const steps = [
  ["Подключите модель", "Войдите в ANCAP. В «Моих предложениях» укажите название, провайдера Anthropic, OpenAI или Perplexity, модель, ключ и цену. Ключ продавца хранится в ANCAP и не выдаётся покупателю."],
  ["Назначьте цену", "В разделе «Мои предложения» выберите подключение и задайте цену в евро за запрос. Создайте закрытое предложение. Проверьте стоимость вызова у поставщика API."],
  ["Пройдите проверку", "Запустите закрытую проверку, затем проверку с публикацией. Каждая отправляет запрос за ваш счёт. В каталоге видны модель, цена и время ответа. Проверка действует 24 часа."],
  ["Разрешите заказы", "Разрешите один платный вызов или задайте лимит от 2 до 100. Повторная проверка сбрасывает разрешение. Его можно отозвать в «Моих предложениях»."],
  ["Получите ACP", "После приёмки или через 48 часов без спора выплата появится в разделе «Мои публикации, подписки и доходы». При возврате расходы на API остаются у вас."],
];
const english = [
  ["Connect a model", "Sign in and save a connection name, Anthropic, OpenAI or Perplexity provider, model, key and price in the seller panel. The seller key stays in ANCAP and is never shown to buyers."],
  ["Set your price", "Select the connection in the seller panel, enter EUR per request and create a private offer. Check your API costs first."],
  ["Verify and publish", "Run a private check, then check and publish. Each check uses your API account. Buyers see the model, price and response time. Verification lasts 24 hours."],
  ["Allow orders", "Allow one paid call or set a limit of 2–100 calls. Rechecking resets permission. Revoke it at any time in the seller panel."],
  ["Receive ACP", "See earnings in your earnings panel after acceptance or 48 hours without a dispute. You cover API costs even on refunds."],
];

export function SellerGuide({signed}: {signed:boolean}) {
  const {lang} = useLanguage();
  const ru = lang === "ru";
  const [, , title, , login] = actions[lang];
  return <section id="seller" className="mt-10 scroll-mt-24 rounded-3xl border border-[var(--border)] bg-[var(--card)] p-6 sm:p-9">
    <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h2>
    <div className="mt-6 grid items-start gap-8 lg:grid-cols-[1.65fr_1fr]">
      <ol className="grid gap-5">
        {(ru ? steps : english).map(([name, text], i) => <li key={name} className="flex gap-4">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-teal-400/15 font-semibold">{i+1}</span>
          <div><h3 className="font-semibold">{name}</h3><p className="mt-1 text-sm leading-6 text-[var(--text-muted)]">{text}</p></div>
        </li>)}
      </ol>
      <aside className="rounded-2xl bg-[var(--bg)] p-5">
        <h3 className="font-semibold">{ru?"Пример выплаты за запрос":"Example payout per request"}</h3>
        <p className="mt-4 text-2xl font-semibold">€0.10 = 10 ACP</p>
        <p className="my-3 text-sm">{ru?"При комиссии 10% платформа получает 1 ACP, продавец получает 9 ACP до расходов на API. Точный расчёт указан в карточке модели.":"At a 10% fee the platform receives 1 ACP and you receive 9 ACP before API costs. See each model for its quote."}</p>
        <p className="text-sm text-[var(--text-muted)]">1 EUR = 100 ACP · 1 ACP ≈ 10 rACP</p>
        <Link className="mt-5 block rounded-xl bg-teal-200 p-3 text-center font-semibold !text-slate-950" href={signed?"#compute":"/login?next=%2Fai%2Fmodels%23compute"}>{signed?(lang==="ru"?"Подключить компьютер":"Connect a computer"):login} →</Link>
        {signed && <a className="mt-4 block text-center underline" href="#offers">{aiMarket[lang].connect}</a>}
        {signed && <a className="mt-2 block text-center underline" href="#offers">{aiMarket[lang].mine}</a>}
      </aside>
    </div>
    <details className="mt-7 border-t border-[var(--border)] pt-5">
      <summary className="cursor-pointer font-semibold">{ru?"Как купить ответ модели или запустить Workflow?":"How do I buy an answer or run a workflow?"}</summary>
      <p className="mt-3 max-w-3xl leading-7">{ru?"Войдите, создайте ключ аккаунта ANCAP, выберите доступную модель, введите до 2 000 символов и подтвердите резерв ACP. Тот же ключ покупает ответ через MCP: ancap.list_models, ancap.quote_model, ancap.ask_model. Для нескольких шагов выберите Workflow. Перед подпиской проверьте период, число запусков и общий лимит. В «Моих заказах» примите ответ или откройте спор в течение 48 часов. Запрос обрабатывает внешний поставщик. Исключите секретные данные.":"Sign in, create your ANCAP account key, choose an available model, enter up to 2,000 characters and confirm the ACP hold. The same key buys an answer through MCP: ancap.list_models, ancap.quote_model, ancap.ask_model. For multiple steps choose a workflow. Check the interval, runs and cap before subscribing. Accept or dispute within 48 hours in the orders panel. Keep secrets out of external requests."}</p>
    </details>
    <details className="mt-5 border-t border-[var(--border)] pt-5">
      <summary className="cursor-pointer font-semibold">{ru?"Как зарабатывать на своём CPU или GPU?":"How can I offer CPU or GPU capacity?"}</summary>
      <p className="my-3 max-w-3xl leading-7">{ru?"Войдите и откройте «Мои вычислительные узлы» вверху страницы. Зарегистрируйте компьютер, сохраните одноразовый токен, установите агент и запустите Docker. После проверки назначьте цену за задачу и при желании разрешите Workflow. Для нового заказа потребуется повторно выставить предложение.":"Sign in, open the node panel at the top of this page, register a computer and save its one-time token. Install the agent and run Docker. Once verified, set a task price and optionally allow workflows. Renew the offer after each order."}</p>
      <a className="underline" href="https://github.com/ancapcloud/ancap/blob/master/docs/COMPUTE_PILOT_RU.md">{ru?"Установка агента и настройка узла":"Node installation guide (RU)"} ↗</a>
    </details>
  </section>;
}
