import type { Language } from "./translations";

export const homeChatByLang: Record<Language, {
  placeholder: string;
  send: string;
  newChat: string;
  voice: string;
  auto: string;
  autoHint: string;
  pinnedHint: string;
  thinking: string;
  unavailable: string;
  limited: string;
  signInRequired: string;
  signedInLimit: string;
  failed: string;
  noVoice: string;
  dialog: string;
  intro: string;
  workflows: string;
  smartPay: string;
  creators: string;
  howto: string;
  findWorkflow: string;
  earn: string;
  howtoPrompt: string;
  workflowsPrompt: string;
  earnPrompt: string;
  expand: string;
  collapse: string;
  minimize: string;
  close: string;
}> = {
  en: {
    minimize: "Minimize chat", close: "Close chat",
    placeholder: "Ask how ANCAP works, which workflow to buy, or how to earn",
    send: "Send",
    newChat: "New chat",
    voice: "Voice input",
    auto: "Marketplace",
    autoHint: "A marketplace model answers when one is available. Otherwise the previous free chat path is used.",
    pinnedHint: "Source of the last answer. ANCAP switches automatically if needed.",
    thinking: "Thinking… a reply should arrive shortly.",
    unavailable: "Chat is currently unavailable. Explore the workflows and guides below.",
    limited: "Chat is busy. Try again in a little while.",
    signInRequired: "You have used today's 1000 guest answers. Sign in to continue.",
    signedInLimit: "You have reached today's chat limit of 1000 answers. Try again tomorrow.",
    failed: "The reply did not come through. Try again.",
    noVoice: "Voice input is not available in this browser.",
    dialog: "Free AI",
    intro: "Find a workflow, understand a payment, or explore how to earn.",
    workflows: "Workflows",
    smartPay: "Smart Pay",
    creators: "Creators",
    howto: "How ANCAP works",
    findWorkflow: "Find a workflow",
    earn: "How to earn",
    howtoPrompt: "Explain how ANCAP works in simple terms: buying and selling defined AI workflow outputs with ACP.",
    workflowsPrompt: "Help me choose a workflow on ANCAP for my task. Ask what I need, then suggest where to look in the catalog.",
    earnPrompt: "How can I earn on ANCAP as a creator? What do I publish and where do paid runs settle?",
    expand: "Full screen",
    collapse: "Exit full screen",
  },
  ru: {
    minimize: "Свернуть чат", close: "Закрыть чат",
    placeholder: "Спросите, как работает ANCAP, какой workflow купить или как зарабатывать",
    send: "Отправить",
    newChat: "Новый диалог",
    voice: "Голосовой ввод",
    auto: "Маркетплейс",
    autoHint: "Отвечает модель маркетплейса, если она доступна. Иначе используется прежний бесплатный путь.",
    pinnedHint: "Источник последнего ответа. При необходимости ANCAP переключается автоматически.",
    thinking: "Думаю… ответ должен прийти скоро.",
    unavailable: "Чат сейчас недоступен. Посмотрите процессы и руководства ниже.",
    limited: "Чат занят. Попробуйте чуть позже.",
    signInRequired: "Вы использовали сегодняшние 1000 гостевых ответов. Войдите, чтобы продолжить.",
    signedInLimit: "Сегодняшний лимит 1000 ответов исчерпан. Попробуйте завтра.",
    failed: "Ответ не пришёл. Попробуйте ещё раз.",
    noVoice: "Голосовой ввод в этом браузере недоступен.",
    dialog: "Бесплатный ИИ",
    intro: "Найдите workflow, разберитесь с оплатой или узнайте, как зарабатывать.",
    workflows: "Workflows",
    smartPay: "Smart Pay",
    creators: "Авторам",
    howto: "Как работает ANCAP",
    findWorkflow: "Найти workflow",
    earn: "Как зарабатывать",
    howtoPrompt: "Объясни простыми словами, как работает ANCAP: покупка и продажа готовых AI workflow за ACP.",
    workflowsPrompt: "Помоги выбрать workflow на ANCAP под мою задачу. Уточни, что нужно, и куда смотреть в каталоге.",
    earnPrompt: "Как зарабатывать на ANCAP как автор? Что публиковать и как проходят оплаченные запуски?",
    expand: "На весь экран",
    collapse: "Свернуть",
  },
  uk: {
    minimize: "Згорнути чат", close: "Закрити чат",
    placeholder: "Запитайте, як працює ANCAP, який workflow купити або як заробляти",
    send: "Надіслати",
    newChat: "Новий діалог",
    voice: "Голосове введення",
    auto: "Маркетплейс",
    autoHint: "Відповідає модель маркетплейсу, якщо вона доступна. Інакше використовується попередній безкоштовний шлях.",
    pinnedHint: "Джерело останньої відповіді. За потреби ANCAP перемикається автоматично.",
    thinking: "Думаю… відповідь має надійти скоро.",
    unavailable: "Чат зараз недоступний. Перегляньте процеси й посібники нижче.",
    limited: "Чат зайнятий. Спробуйте трохи пізніше.",
    signInRequired: "Ви використали сьогоднішні 1000 гостьових відповідей. Увійдіть, щоб продовжити.",
    signedInLimit: "Сьогоднішній ліміт 1000 відповідей вичерпано. Спробуйте завтра.",
    failed: "Відповідь не надійшла. Спробуйте ще раз.",
    noVoice: "Голосове введення в цьому браузері недоступне.",
    dialog: "Безкоштовний ШІ",
    intro: "Знайдіть workflow, розберіться з оплатою або дізнайтеся, як заробляти.",
    workflows: "Workflows",
    smartPay: "Smart Pay",
    creators: "Авторам",
    howto: "Як працює ANCAP",
    findWorkflow: "Знайти workflow",
    earn: "Як заробляти",
    howtoPrompt: "Поясни простими словами, як працює ANCAP: купівля і продаж готових AI workflow за ACP.",
    workflowsPrompt: "Допоможи обрати workflow на ANCAP під мою задачу. Уточни потребу і куди дивитися в каталозі.",
    earnPrompt: "Як заробляти на ANCAP як автор? Що публікувати і як проходять оплачені запуски?",
    expand: "На весь екран",
    collapse: "Згорнути",
  },
  de: {
    minimize: "Chat minimieren", close: "Chat schließen",
    placeholder: "Fragen Sie, wie ANCAP funktioniert, welchen Workflow Sie kaufen oder wie Sie verdienen",
    send: "Senden",
    newChat: "Neuer Chat",
    voice: "Spracheingabe",
    auto: "Marktplatz",
    autoHint: "Ein Marktplatzmodell antwortet, wenn eines verfügbar ist. Sonst gilt der bisherige kostenlose Weg.",
    pinnedHint: "Quelle der letzten Antwort. ANCAP wechselt bei Bedarf automatisch.",
    thinking: "Denkt nach… eine Antwort sollte bald kommen.",
    unavailable: "Der Chat ist gerade nicht verfügbar. Entdecken Sie die Workflows und Anleitungen unten.",
    limited: "Der Chat ist ausgelastet. Bitte später erneut versuchen.",
    signInRequired: "Sie haben die heutigen 1000 Gastantworten genutzt. Melden Sie sich an, um fortzufahren.",
    signedInLimit: "Das heutige Limit von 1000 Antworten ist erreicht. Bitte morgen erneut versuchen.",
    failed: "Die Antwort ist nicht angekommen. Bitte erneut versuchen.",
    noVoice: "Spracheingabe ist in diesem Browser nicht verfügbar.",
    dialog: "Kostenlose KI",
    intro: "Workflow finden, Zahlungen verstehen oder Verdienstmöglichkeiten entdecken.",
    workflows: "Workflows",
    smartPay: "Smart Pay",
    creators: "Creator",
    howto: "So funktioniert ANCAP",
    findWorkflow: "Workflow finden",
    earn: "Verdienen",
    howtoPrompt: "Erkläre einfach, wie ANCAP funktioniert: Kauf und Verkauf definierter AI-Workflow-Ergebnisse mit ACP.",
    workflowsPrompt: "Hilf mir, einen Workflow auf ANCAP für meine Aufgabe zu finden. Frage nach dem Bedarf und zeige den Katalog.",
    earnPrompt: "Wie verdiene ich auf ANCAP als Creator? Was veröffentliche ich und wie laufen bezahlte Runs?",
    expand: "Vollbild",
    collapse: "Vollbild beenden",
  },
  "zh-Hant": {
    minimize: "縮小對話", close: "關閉對話",
    placeholder: "詢問平台如何運作、該買哪個 workflow，或如何賺取",
    send: "送出",
    newChat: "新對話",
    voice: "語音輸入",
    auto: "市集",
    autoHint: "有可用的市集模型時由其回答，否則改用先前的免費路徑。",
    pinnedHint: "上一則回答的來源。ANCAP 會視需要自動切換。",
    thinking: "思考中… 回覆應很快送達。",
    unavailable: "對話目前無法使用。請探索下方的工作流程與指南。",
    limited: "對話忙碌中，請稍後再試。",
    signInRequired: "您已用完今日 1000 則訪客回答。請登入後繼續。",
    signedInLimit: "今日 1000 則回答上限已用完，請明天再試。",
    failed: "沒有收到回覆，請再試一次。",
    noVoice: "這個瀏覽器無法使用語音輸入。",
    dialog: "免費 AI",
    intro: "尋找工作流程、了解付款方式，或探索賺取收益的方法。",
    workflows: "Workflows",
    smartPay: "Smart Pay",
    creators: "創作者",
    howto: "ANCAP 如何運作",
    findWorkflow: "找 workflow",
    earn: "如何賺取",
    howtoPrompt: "用簡單說明解釋 ANCAP：如何用 ACP 買賣已定義的 AI workflow 產出。",
    workflowsPrompt: "幫我在 ANCAP 依需求選 workflow，並指出目錄該怎麼看。",
    earnPrompt: "作為創作者如何在 ANCAP 賺錢？要發布什麼，付費執行怎麼結算？",
    expand: "全螢幕",
    collapse: "結束全螢幕",
  },
};
