"use client";

import Link from "next/link";
import { useLanguage } from "@/components/LanguageProvider";
import { aiMarket } from "@/locales/aiMarket";
import { ConnectComputer } from "./ConnectComputer";

const actions = {
  ru: ["Выбрать модель", "Стать продавцом", "Как подключить свой ИИ", "Перейти в Studio", "Войти в ANCAP"],
  en: ["Browse models", "Sell AI access", "How to list your AI", "Open Studio", "Sign in to ANCAP"],
  uk: ["Вибрати модель", "Стати продавцем", "Як підключити свій ШІ", "Відкрити Studio", "Увійти в ANCAP"],
  de: ["Modelle ansehen", "KI anbieten", "Eigene KI verbinden", "Studio öffnen", "Bei ANCAP anmelden"],
  "zh-Hant": ["選擇模型", "成為賣家", "如何連接您的 AI", "開啟 Studio", "登入 ANCAP"],
};

const connectLabel = {
  ru: "Подключить компьютер",
  en: "Connect a computer",
  uk: "Підключити комп’ютер",
  de: "Computer verbinden",
  "zh-Hant": "連接電腦",
};

const bannerIntro = {
  ru: "Закажите ответ модели, соберите Workflow или подключите свой ИИ и получайте ACP за выполненные запросы.",
  en: "Order a model response, build a workflow or earn ACP by connecting your own AI.",
  uk: "Замовте відповідь моделі, зберіть Workflow або підключіть свій ШІ й отримуйте ACP за виконані запити.",
  de: "Bestellen Sie eine Modellantwort, bauen Sie einen Workflow oder verdienen Sie ACP, indem Sie Ihre eigene KI verbinden.",
  "zh-Hant": "下單取得模型回答、組合工作流程，或連接自己的 AI 以賺取 ACP。",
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
          {bannerIntro[lang]}
        </p>
        <div className={`mt-6 flex flex-wrap gap-3 text-sm font-semibold ${compact ? "max-sm:flex-col" : ""}`}>
          {compact ? <Link className="inline-flex min-h-12 items-center justify-center rounded-xl bg-teal-200 px-5 py-3 !text-slate-950 hover:bg-teal-100 max-sm:w-full" href="/ai/models#catalog">{browse} ↗</Link>
            : <a className="rounded-xl bg-teal-200 px-5 py-3 !text-slate-950 hover:bg-teal-100" href="#catalog">{browse} ↗</a>}
          {compact ? <Link className="inline-flex min-h-12 items-center justify-center rounded-xl border border-slate-400 px-5 py-3 !text-white hover:bg-white/10 max-sm:w-full" href="/ai/models#compute">{connectLabel[lang]}</Link>
            : <a className="rounded-xl border border-slate-400 px-5 py-3 !text-white hover:bg-white/10" href="#compute">{connectLabel[lang]}</a>}
          {compact ? <Link className="inline-flex min-h-12 items-center justify-center rounded-xl border border-slate-500/70 px-5 py-3 !text-slate-200 hover:bg-white/10 max-sm:w-full" href="/ai/models#seller">{sell}</Link>
            : <a className="rounded-xl border border-slate-400 px-5 py-3 !text-white hover:bg-white/10" href="#seller">{sell}</a>}
          {!compact && <a className="px-2 py-3 text-slate-100 underline underline-offset-4" href="#recipes">Workflow ↓</a>}
        </div>
      </div>
    </section>
  );
}

const steps = {
  ru: [
    ["Подключите модель", "Войдите в ANCAP. В «Моих предложениях» укажите название, провайдера Anthropic, OpenAI или Perplexity, модель, ключ и цену. Ключ продавца хранится в ANCAP и не выдаётся покупателю."],
    ["Назначьте цену", "В разделе «Мои предложения» выберите подключение и задайте цену в евро за запрос. Создайте закрытое предложение. Проверьте стоимость вызова у поставщика API."],
    ["Пройдите проверку", "Запустите закрытую проверку, затем проверку с публикацией. Каждая отправляет запрос за ваш счёт. В каталоге видны модель, цена и время ответа. Проверка действует 24 часа."],
    ["Разрешите заказы", "Разрешите один платный вызов или задайте лимит от 2 до 100. Повторная проверка сбрасывает разрешение. Его можно отозвать в «Моих предложениях»."],
    ["Получите ACP", "После приёмки или через 48 часов без спора выплата появится в разделе «Мои публикации, подписки и доходы». При возврате расходы на API остаются у вас."],
  ],
  en: [
    ["Connect a model", "Sign in and save a connection name, Anthropic, OpenAI or Perplexity provider, model, key and price in the seller panel. The seller key stays in ANCAP and is never shown to buyers."],
    ["Set your price", "Select the connection in the seller panel, enter EUR per request and create a private offer. Check your API costs first."],
    ["Verify and publish", "Run a private check, then check and publish. Each check uses your API account. Buyers see the model, price and response time. Verification lasts 24 hours."],
    ["Allow orders", "Allow one paid call or set a limit of 2–100 calls. Rechecking resets permission. Revoke it at any time in the seller panel."],
    ["Receive ACP", "See earnings in your earnings panel after acceptance or 48 hours without a dispute. You cover API costs even on refunds."],
  ],
  uk: [
    ["Підключіть модель", "Увійдіть в ANCAP. У «Моїх пропозиціях» вкажіть назву, провайдера Anthropic, OpenAI або Perplexity, модель, ключ і ціну. Ключ продавця зберігається в ANCAP і не видається покупцю."],
    ["Призначте ціну", "У розділі «Мої пропозиції» виберіть підключення і задайте ціну в євро за запит. Створіть закриту пропозицію. Перевірте вартість виклику в постачальника API."],
    ["Пройдіть перевірку", "Запустіть закриту перевірку, потім перевірку з публікацією. Кожна надсилає запит вашим коштом. У каталозі видно модель, ціну і час відповіді. Перевірка діє 24 години."],
    ["Дозвольте замовлення", "Дозвольте один платний виклик або задайте ліміт від 2 до 100. Повторна перевірка скидає дозвіл. Його можна відкликати в «Моїх пропозиціях»."],
    ["Отримайте ACP", "Після приймання або через 48 годин без спору виплата з’явиться в розділі доходів. У разі повернення витрати на API лишаються у вас."],
  ],
  de: [
    ["Modell verbinden", "Anmelden und im Verkäuferbereich Name, Anbieter Anthropic, OpenAI oder Perplexity, Modell, Schlüssel und Preis speichern. Der Verkäuferschlüssel bleibt in ANCAP und wird Käufern nicht gezeigt."],
    ["Preis festlegen", "Im Verkäuferbereich die Verbindung wählen und den Preis in EUR pro Anfrage eintragen. Zuerst ein privates Angebot anlegen. API-Kosten vorher prüfen."],
    ["Prüfen und veröffentlichen", "Zuerst privat prüfen, dann prüfen und veröffentlichen. Jede Prüfung nutzt Ihr API-Konto. Käufer sehen Modell, Preis und Antwortzeit. Die Prüfung gilt 24 Stunden."],
    ["Aufträge erlauben", "Einen bezahlten Aufruf erlauben oder ein Limit von 2–100 setzen. Eine erneute Prüfung setzt die Erlaubnis zurück. Widerruf jederzeit im Verkäuferbereich."],
    ["ACP erhalten", "Nach Annahme oder 48 Stunden ohne Einspruch erscheint die Auszahlung im Einnahmenbereich. API-Kosten bleiben auch bei Erstattung bei Ihnen."],
  ],
  "zh-Hant": [
    ["連接模型", "登入 ANCAP，在賣家面板填寫名稱、Anthropic、OpenAI 或 Perplexity 供應商、模型、金鑰與價格。賣家金鑰留在 ANCAP，不會提供給買家。"],
    ["設定價格", "在賣家面板選擇連線，並以每次請求的歐元設定價格。先建立私人方案，並確認 API 成本。"],
    ["驗證並發布", "先做私人檢查，再檢查並發布。每次檢查使用您的 API 帳戶。買家會看到模型、價格與回應時間。驗證有效 24 小時。"],
    ["允許訂單", "允許一次付費呼叫，或設定 2 至 100 次上限。重新驗證會重設許可，可隨時在賣家面板撤銷。"],
    ["收取 ACP", "驗收後或 48 小時無爭議後，收入會出現在收入面板。即使退款，API 費用仍由您負擔。"],
  ],
};

const payout = {
  ru: { title: "Пример выплаты за запрос", body: "При комиссии 10% платформа получает 1 ACP, продавец получает 9 ACP до расходов на API. Точный расчёт указан в карточке модели." },
  en: { title: "Example payout per request", body: "At a 10% fee the platform receives 1 ACP and you receive 9 ACP before API costs. See each model for its quote." },
  uk: { title: "Приклад виплати за запит", body: "За комісії 10% платформа отримує 1 ACP, продавець отримує 9 ACP до витрат на API. Точний розрахунок є в картці моделі." },
  de: { title: "Beispielauszahlung pro Anfrage", body: "Bei 10% Gebühr erhält die Plattform 1 ACP und Sie 9 ACP vor API-Kosten. Die genaue Summe steht auf der Modellkarte." },
  "zh-Hant": { title: "每次請求的撥款範例", body: "手續費 10% 時，平台取得 1 ACP，您在扣除 API 成本前取得 9 ACP。精確金額見模型卡片。" },
};

const buyHelp = {
  ru: { title: "Как купить ответ модели или запустить Workflow?", body: "Войдите, создайте ключ аккаунта ANCAP, выберите доступную модель, введите до 2 000 символов и подтвердите резерв ACP. Тот же ключ покупает ответ через MCP: ancap.list_models, ancap.quote_model, ancap.ask_model. Для нескольких шагов выберите Workflow. Перед подпиской проверьте период, число запусков и общий лимит. В «Моих заказах» примите ответ или откройте спор в течение 48 часов. Запрос обрабатывает внешний поставщик. Исключите секретные данные." },
  en: { title: "How do I buy an answer or run a workflow?", body: "Sign in, create your ANCAP account key, choose an available model, enter up to 2,000 characters and confirm the ACP hold. The same key buys an answer through MCP: ancap.list_models, ancap.quote_model, ancap.ask_model. For multiple steps choose a workflow. Check the interval, runs and cap before subscribing. Accept or dispute within 48 hours in the orders panel. Keep secrets out of external requests." },
  uk: { title: "Як купити відповідь моделі або запустити Workflow?", body: "Увійдіть, створіть ключ акаунта ANCAP, виберіть доступну модель, введіть до 2 000 символів і підтвердьте резерв ACP. Той самий ключ купує відповідь через MCP: ancap.list_models, ancap.quote_model, ancap.ask_model. Для кількох кроків виберіть Workflow. Перед підпискою перевірте період, кількість запусків і загальний ліміт. У замовленнях прийміть відповідь або відкрийте спір протягом 48 годин. Не передавайте секретні дані." },
  de: { title: "Wie kaufe ich eine Antwort oder starte einen Workflow?", body: "Anmelden, ANCAP-Kontoschlüssel erstellen, ein verfügbares Modell wählen, bis zu 2.000 Zeichen eingeben und die ACP-Reservierung bestätigen. Derselbe Schlüssel kauft eine Antwort über MCP: ancap.list_models, ancap.quote_model, ancap.ask_model. Für mehrere Schritte einen Workflow wählen. Vor dem Abo Intervall, Läufe und Limit prüfen. Innerhalb von 48 Stunden im Auftragsbereich annehmen oder Einspruch einlegen. Keine Geheimnisse senden." },
  "zh-Hant": { title: "如何購買模型回答或執行工作流程？", body: "登入後建立 ANCAP 帳戶金鑰，選擇可用模型，輸入最多 2,000 字元並確認預留 ACP。同一金鑰可透過 MCP 購買回答：ancap.list_models、ancap.quote_model、ancap.ask_model。多步驟請選工作流程。訂閱前請確認週期、次數與上限。請於 48 小時內在訂單區接受或提出爭議。請勿傳送機密資料。" },
};

export function GuestCompute() {
  const { lang } = useLanguage();
  const c = aiMarket[lang];
  return <section id="compute" className="mt-8 scroll-mt-24 rounded-2xl border-2 border-emerald-500/40 bg-[var(--card)] p-5 sm:p-7">
    <h2 className="text-2xl font-semibold tracking-tight">{c.computeGuestTitle}</h2>
    <p className="mt-2 text-sm leading-6 text-[var(--text-muted)]">{c.computeGuestLead}</p>
    <ConnectComputer />
    <Link className="mt-4 inline-block rounded-xl bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950" href="/login?next=%2Fcomputer-help">{c.computeSignIn}</Link>
  </section>;
}

export function SellerGuide({signed}: {signed:boolean}) {
  const {lang} = useLanguage();
  const [, , title] = actions[lang];
  const copy = aiMarket[lang];
  return <section id="seller" className="mt-10 scroll-mt-24 rounded-3xl border border-[var(--border)] bg-[var(--card)] p-6 sm:p-9">
    <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h2>
    <div className="mt-6 grid items-start gap-8 lg:grid-cols-[1.65fr_1fr]">
      <ol className="grid gap-5">
        {steps[lang].map(([name, text], i) => <li key={name} className="flex gap-4">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-teal-400/15 font-semibold">{i+1}</span>
          <div><h3 className="font-semibold">{name}</h3><p className="mt-1 text-sm leading-6 text-[var(--text-muted)]">{text}</p></div>
        </li>)}
      </ol>
      <aside className="rounded-2xl bg-[var(--bg)] p-5">
        <h3 className="font-semibold">{payout[lang].title}</h3>
        <p className="mt-4 text-2xl font-semibold">€0.10 = 10 ACP</p>
        <p className="my-3 text-sm">{payout[lang].body}</p>
        <p className="text-sm text-[var(--text-muted)]">1 EUR = 100 ACP · 1 ACP ≈ 10 rACP</p>
        <a className="mt-5 block rounded-xl bg-teal-200 p-3 text-center font-semibold !text-slate-950" href="#compute">{connectLabel[lang]} →</a>
        {signed && <a className="mt-4 block text-center underline" href="#offers">{copy.connect}</a>}
        {signed && <a className="mt-2 block text-center underline" href="#offers">{copy.mine}</a>}
      </aside>
    </div>
    <details className="mt-7 border-t border-[var(--border)] pt-5">
      <summary className="cursor-pointer font-semibold">{buyHelp[lang].title}</summary>
      <p className="mt-3 max-w-3xl leading-7">{buyHelp[lang].body}</p>
    </details>
    <p className="mt-5 border-t border-[var(--border)] pt-5 text-sm">
      <Link href="/computer-help" className="underline">{lang==="ru"?"Получить бесплатную команду":lang==="de"?"Kostenlosen Installationsbefehl holen":lang==="uk"?"Отримати безкоштовну команду":lang==="zh-Hant"?"取得免費安裝指令":"Get the free install command"}</Link>
      {" · "}
      <Link href="/connect-earn" className="underline">{lang==="ru"?"Подключить и заработать":lang==="de"?"Verbinden und verdienen":lang==="uk"?"Підключити і заробити":lang==="zh-Hant"?"連接並賺取":"Connect and earn"}</Link>
    </p>
  </section>;
}
