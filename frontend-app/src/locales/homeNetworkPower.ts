import type { Language } from "./translations";

type Copy = {
  title: string;
  lead: string;
  unknown: string;
  online: string;
  idle: string;
  cpu: string;
  ram: string;
  gpus: string;
  models: string;
  noModels: string;
  reserve: string;
  reserveSufficient: string;
  reserveThin: string;
  reserveUnknown: string;
  rate: string;
  free: string;
};

const en: Copy = {
  title: "Measured network power",
  lead: "These numbers come only from joined opted-in nodes that already reported a signal. Missing measurements stay unknown.",
  unknown: "Unknown",
  online: "Joined nodes online",
  idle: "Measured spare nodes",
  cpu: "Measured spare CPU threads",
  ram: "Measured free memory",
  gpus: "Measured spare GPUs",
  models: "Models reported by those nodes",
  noModels: "No models reported",
  reserve: "Health reserve",
  reserveSufficient: "Sufficient",
  reserveThin: "Thin",
  reserveUnknown: "Unknown",
  rate: "1 EUR = 100 ACP",
  free: "Public chat and computer help stay free.",
};

export const homeNetworkPowerByLang: Record<Language, Copy> = {
  en,
  ru: {
    title: "Измеренная мощность сети",
    lead: "Числа берутся только со вступивших нод с действующим согласием, которые уже прислали сигнал. Если измерения нет, поле остаётся неизвестным.",
    unknown: "Неизвестно",
    online: "Вступившие ноды в сети",
    idle: "Измеренные свободные ноды",
    cpu: "Измеренные свободные потоки CPU",
    ram: "Измеренная свободная память",
    gpus: "Измеренные свободные GPU",
    models: "Модели, заявленные этими нодами",
    noModels: "Модели не заявлены",
    reserve: "Резерв боеготовности",
    reserveSufficient: "Достаточен",
    reserveThin: "Тонкий",
    reserveUnknown: "Неизвестен",
    rate: "1 EUR = 100 ACP",
    free: "Публичный чат и помощь с компьютером остаются бесплатными.",
  },
  uk: {
    title: "Виміряна потужність мережі",
    lead: "Числа беруться лише зі вступивших нод із чинною згодою, які вже надіслали сигнал. Якщо вимірювання немає, поле лишається невідомим.",
    unknown: "Невідомо",
    online: "Вступивші ноди в мережі",
    idle: "Виміряні вільні ноди",
    cpu: "Виміряні вільні потоки CPU",
    ram: "Виміряна вільна пам'ять",
    gpus: "Виміряні вільні GPU",
    models: "Моделі, заявлені цими нодами",
    noModels: "Моделі не заявлені",
    reserve: "Резерв готовності",
    reserveSufficient: "Достатній",
    reserveThin: "Тонкий",
    reserveUnknown: "Невідомий",
    rate: "1 EUR = 100 ACP",
    free: "Публічний чат і допомога з комп'ютером лишаються безкоштовними.",
  },
  de: {
    title: "Gemessene Netzleistung",
    lead: "Diese Zahlen stammen nur von beigetretenen Knoten mit gültiger Zustimmung, die bereits ein Signal gemeldet haben. Fehlende Messungen bleiben unbekannt.",
    unknown: "Unbekannt",
    online: "Beigetretene Knoten online",
    idle: "Gemessene freie Knoten",
    cpu: "Gemessene freie CPU-Threads",
    ram: "Gemessener freier Speicher",
    gpus: "Gemessene freie GPUs",
    models: "Von diesen Knoten gemeldete Modelle",
    noModels: "Keine Modelle gemeldet",
    reserve: "Bereitschaftsreserve",
    reserveSufficient: "Ausreichend",
    reserveThin: "Dünn",
    reserveUnknown: "Unbekannt",
    rate: "1 EUR = 100 ACP",
    free: "Öffentlicher Chat und Computerhilfe bleiben kostenlos.",
  },
  "zh-Hant": {
    title: "已測量的網路算力",
    lead: "這些數字只來自已加入且同意仍有效、並已回報訊號的節點。沒有測量時，欄位維持未知。",
    unknown: "未知",
    online: "在線已加入節點",
    idle: "已測量的空閒節點",
    cpu: "已測量的空閒 CPU 執行緒",
    ram: "已測量的可用記憶體",
    gpus: "已測量的空閒 GPU",
    models: "這些節點回報的模型",
    noModels: "尚未回報模型",
    reserve: "健康預備",
    reserveSufficient: "足夠",
    reserveThin: "偏薄",
    reserveUnknown: "未知",
    rate: "1 EUR = 100 ACP",
    free: "公開聊天與電腦協助維持免費。",
  },
};
