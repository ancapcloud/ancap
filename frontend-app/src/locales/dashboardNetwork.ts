import type { Language } from "./translations";

export type DashboardNetworkCopy = {
  eyebrow: string;
  title: string;
  lead: string;
  live: string;
  unavailable: string;
  loading: string;
  online: string;
  idle: string;
  cpu: string;
  ram: string;
  gpus: string;
  nodesChart: string;
  capacityChart: string;
  history: string;
  models: string;
  noModels: string;
  reserve: string;
  reserveSufficient: string;
  reserveThin: string;
  reserveUnknown: string;
  rate: string;
  free: string;
  overview: string;
  overviewLead: string;
  statsUnavailable: string;
  more: string;
  shortcuts: string;
  shortcutsLead: string;
  workspace: string;
  market: string;
  money: string;
  community: string;
};

const en: DashboardNetworkCopy = {
  eyebrow: "Live compute network",
  title: "Network capacity",
  lead: "Charts use only joined opted-in nodes that already reported a signal. Missing measurements stay unavailable.",
  live: "Live",
  unavailable: "Unavailable",
  loading: "Reading live network data…",
  online: "Online nodes",
  idle: "Idle capacity",
  cpu: "Spare CPU threads",
  ram: "Free memory",
  gpus: "Spare GPUs",
  nodesChart: "Online and idle nodes",
  capacityChart: "Reported spare CPU, GPU, and memory",
  history: "Readings from this visit",
  models: "Models reported by idle nodes",
  noModels: "No models reported",
  reserve: "Health reserve",
  reserveSufficient: "Sufficient",
  reserveThin: "Thin",
  reserveUnknown: "Unknown",
  rate: "1 EUR = 100 ACP",
  free: "Public chat and computer help stay free.",
  overview: "Your workspace",
  overviewLead: "Counts come from your signed-in lists. A missing list stays unavailable.",
  statsUnavailable: "Unavailable",
  more: "+",
  shortcuts: "Go to a module",
  shortcutsLead: "Grouped links for work, market, money, and community.",
  workspace: "Workspace",
  market: "Market",
  money: "Money",
  community: "Community",
};

export const dashboardNetworkByLang: Record<Language, DashboardNetworkCopy> = {
  en,
  ru: {
    ...en,
    eyebrow: "Живая вычислительная сеть",
    title: "Мощность сети",
    lead: "Графики берут только вступившие ноды с действующим согласием, которые уже прислали сигнал. Если измерения нет, поле остаётся недоступным.",
    live: "Сейчас",
    unavailable: "Недоступно",
    loading: "Читаем живые данные сети…",
    online: "Ноды в сети",
    idle: "Свободная мощность",
    cpu: "Свободные потоки CPU",
    ram: "Свободная память",
    gpus: "Свободные GPU",
    nodesChart: "Ноды в сети и свободные ноды",
    capacityChart: "Заявленные свободные CPU, GPU и память",
    history: "Показания за этот визит",
    models: "Модели, заявленные свободными нодами",
    noModels: "Модели не заявлены",
    reserve: "Резерв боеготовности",
    reserveSufficient: "Достаточен",
    reserveThin: "Тонкий",
    reserveUnknown: "Неизвестен",
    free: "Публичный чат и помощь с компьютером остаются бесплатными.",
    overview: "Ваше рабочее место",
    overviewLead: "Счётчики берутся из ваших списков после входа. Если список не получен, поле остаётся недоступным.",
    statsUnavailable: "Недоступно",
    shortcuts: "Перейти в модуль",
    shortcutsLead: "Ссылки собраны по работе, рынку, деньгам и сообществу.",
    workspace: "Работа",
    market: "Рынок",
    money: "Деньги",
    community: "Сообщество",
  },
  uk: {
    ...en,
    eyebrow: "Жива обчислювальна мережа",
    title: "Потужність мережі",
    lead: "Графіки беруть лише вступивші ноди з чинною згодою, які вже надіслали сигнал. Якщо вимірювання немає, поле лишається недоступним.",
    live: "Зараз",
    unavailable: "Недоступно",
    loading: "Читаємо живі дані мережі…",
    online: "Ноди в мережі",
    idle: "Вільна потужність",
    cpu: "Вільні потоки CPU",
    ram: "Вільна пам'ять",
    gpus: "Вільні GPU",
    nodesChart: "Ноди в мережі та вільні ноди",
    capacityChart: "Заявлені вільні CPU, GPU і пам'ять",
    history: "Покази за цей візит",
    models: "Моделі, заявлені вільними нодами",
    noModels: "Моделі не заявлені",
    reserve: "Резерв готовності",
    reserveSufficient: "Достатній",
    reserveThin: "Тонкий",
    reserveUnknown: "Невідомий",
    free: "Публічний чат і допомога з комп'ютером лишаються безкоштовними.",
    overview: "Ваше робоче місце",
    overviewLead: "Лічильники беруться з ваших списків після входу. Якщо список не отримано, поле лишається недоступним.",
    statsUnavailable: "Недоступно",
    shortcuts: "Перейти до модуля",
    shortcutsLead: "Посилання зібрані за роботою, ринком, грошима та спільнотою.",
    workspace: "Робота",
    market: "Ринок",
    money: "Гроші",
    community: "Спільнота",
  },
  de: {
    ...en,
    eyebrow: "Live-Rechennetz",
    title: "Netzkapazität",
    lead: "Die Diagramme nutzen nur beigetretene Knoten mit gültiger Zustimmung, die bereits ein Signal gemeldet haben. Fehlende Messungen bleiben nicht verfügbar.",
    live: "Live",
    unavailable: "Nicht verfügbar",
    loading: "Live-Netzdaten werden gelesen…",
    online: "Knoten online",
    idle: "Freie Kapazität",
    cpu: "Freie CPU-Threads",
    ram: "Freier Speicher",
    gpus: "Freie GPUs",
    nodesChart: "Online- und freie Knoten",
    capacityChart: "Gemeldete freie CPU, GPU und Speicher",
    history: "Messwerte dieses Besuchs",
    models: "Von freien Knoten gemeldete Modelle",
    noModels: "Keine Modelle gemeldet",
    reserve: "Bereitschaftsreserve",
    reserveSufficient: "Ausreichend",
    reserveThin: "Dünn",
    reserveUnknown: "Unbekannt",
    free: "Öffentlicher Chat und Computerhilfe bleiben kostenlos.",
    overview: "Ihr Arbeitsbereich",
    overviewLead: "Zahlen stammen aus Ihren Listen nach der Anmeldung. Fehlt eine Liste, bleibt das Feld nicht verfügbar.",
    statsUnavailable: "Nicht verfügbar",
    shortcuts: "Modul öffnen",
    shortcutsLead: "Links nach Arbeit, Markt, Geld und Community gruppiert.",
    workspace: "Arbeitsbereich",
    market: "Markt",
    money: "Geld",
    community: "Community",
  },
  "zh-Hant": {
    ...en,
    eyebrow: "即時運算網路",
    title: "網路容量",
    lead: "圖表只使用已加入且同意仍有效、並已回報訊號的節點。沒有測量時，欄位維持無法提供。",
    live: "即時",
    unavailable: "無法提供",
    loading: "正在讀取即時網路資料…",
    online: "在線節點",
    idle: "空閒容量",
    cpu: "空閒 CPU 執行緒",
    ram: "可用記憶體",
    gpus: "空閒 GPU",
    nodesChart: "在線與空閒節點",
    capacityChart: "已回報的空閒 CPU、GPU 與記憶體",
    history: "本次造訪的讀數",
    models: "空閒節點回報的模型",
    noModels: "尚未回報模型",
    reserve: "健康預備",
    reserveSufficient: "足夠",
    reserveThin: "偏薄",
    reserveUnknown: "未知",
    free: "公開聊天與電腦協助維持免費。",
    overview: "你的工作區",
    overviewLead: "數字來自登入後的清單。清單無法取得時，欄位維持無法提供。",
    statsUnavailable: "無法提供",
    shortcuts: "前往模組",
    shortcutsLead: "依工作、市場、資金與社群分組。",
    workspace: "工作區",
    market: "市場",
    money: "資金",
    community: "社群",
  },
};
