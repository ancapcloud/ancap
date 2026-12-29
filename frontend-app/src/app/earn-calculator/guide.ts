import type { Language } from "@/locales/translations";

type Guide = {
  heading: string;
  measure: string;
  example: string;
  limits: string;
  breakEven: string;
  noPaidHours: string;
  paidHours: string;
};

export const calculatorGuide: Record<Language, Guide> = {
  en: {
    heading: "How to estimate your electricity break-even",
    measure: "Use the average power drawn from the wall during the time you plan to share your device, including idle time. Paid share means the fraction of those online hours that you assume are paid, not a forecast of demand.",
    example: "Illustrative example: 150 W for 8 hours a day over 30 days uses 36 kWh. At €0.30/kWh it costs €10.80. If 25% of the 240 online hours are paid, the electricity-only break-even rate is €0.18 per paid hour. With no paid hours, electricity still costs €10.80.",
    limits: "The calculator uses hypothetical euro rates, not a current ANCAP offer or a conversion quote for ACP. Actual rewards are recorded for completed eligible work, not simply hours online. This calculation excludes hardware wear, network costs, taxes and other expenses.",
    breakEven: "Electricity-only break-even per paid hour (approx.)",
    noPaidHours: "Not applicable: no paid hours",
    paidHours: "Assumed paid hours",
  },
  ru: {
    heading: "Как оценить окупаемость электричества",
    measure: "Укажите среднюю мощность из розетки за всё время планируемого использования устройства, включая простой. Доля оплаченных часов — ваше допущение о части времени онлайн, а не прогноз спроса.",
    example: "Пример расчёта: 150 Вт по 8 часов в сутки за 30 дней — 36 кВт·ч. При €0,30/кВт·ч это €10,80. Если из 240 часов оплачиваются 25%, для покрытия электричества нужно €0,18 за оплаченный час. Без оплаченных часов электричество всё равно стоит €10,80.",
    limits: "Калькулятор использует условные ставки в евро, а не действующее предложение ANCAP или курс обмена ACP. Реальные вознаграждения записываются за завершённую подходящую работу, а не за часы онлайн. Износ оборудования, связь, налоги и другие расходы не включены.",
    breakEven: "Ставка для покрытия электричества за оплаченный час (примерно)",
    noPaidHours: "Не рассчитывается: нет оплаченных часов",
    paidHours: "Предполагаемые оплаченные часы",
  },
  uk: {
    heading: "Як оцінити окупність електроенергії",
    measure: "Вкажіть середню потужність із розетки за весь запланований час використання пристрою, включно з простоєм. Частка оплачених годин — ваше припущення, а не прогноз попиту.",
    example: "Приклад: 150 Вт по 8 годин на день протягом 30 днів — 36 кВт·год. За €0,30/кВт·год це €10,80. Якщо оплачуються 25% із 240 годин, для покриття електрики потрібно €0,18 за оплачену годину. Без оплачених годин електрика все одно коштує €10,80.",
    limits: "Калькулятор використовує умовні ставки в євро, а не чинну пропозицію ANCAP чи курс обміну ACP. Реальні винагороди записуються за завершену відповідну роботу, а не за години онлайн. Знос обладнання, зв’язок, податки та інші витрати не включено.",
    breakEven: "Ставка для покриття електрики за оплачену годину (приблизно)",
    noPaidHours: "Не розраховується: немає оплачених годин",
    paidHours: "Припущені оплачені години",
  },
  de: {
    heading: "So berechnen Sie die Deckung der Stromkosten",
    measure: "Geben Sie die durchschnittliche Leistungsaufnahme an der Steckdose während der geplanten Nutzungszeit ein, einschließlich Leerlauf. Der bezahlte Anteil der Online-Zeit ist eine Annahme und keine Nachfrageprognose.",
    example: "Rechenbeispiel: 150 W für täglich 8 Stunden über 30 Tage ergeben 36 kWh. Bei 0,30 €/kWh kostet das 10,80 €. Werden 25 % der 240 Stunden bezahlt, sind zur Stromkostendeckung 0,18 € je bezahlter Stunde nötig. Ohne bezahlte Stunden fallen trotzdem 10,80 € Stromkosten an.",
    limits: "Der Rechner nutzt hypothetische Euro-Beträge, kein aktuelles ANCAP-Angebot und keinen ACP-Wechselkurs. Vergütungen werden für abgeschlossene berechtigte Arbeit erfasst, nicht für bloße Online-Zeit. Verschleiß, Internet, Steuern und weitere Kosten fehlen in der Rechnung.",
    breakEven: "Stromkostendeckung je bezahlter Stunde (ca.)",
    noPaidHours: "Nicht berechenbar: keine bezahlten Stunden",
    paidHours: "Angenommene bezahlte Stunden",
  },
  "zh-Hant": {
    heading: "如何估算電費損益平衡",
    measure: "請輸入裝置在預計共享期間的平均插座耗電功率，包含閒置時間。付費時數比例是您對上線時間中獲得報酬比例的假設，不是需求預測。",
    example: "計算範例：150 W 每天使用 8 小時、共 30 天，耗電 36 kWh。每 kWh 0.30 歐元，電費為 10.80 歐元。如果 240 小時中有 25% 獲得報酬，每個付費小時需 0.18 歐元才能支付電費。即使沒有付費時數，電費仍為 10.80 歐元。",
    limits: "此計算採用假設的歐元費率，並非 ANCAP 現有報價或 ACP 兌換匯率。實際獎勵只會因完成符合條件的工作而記錄，而非單純上線。未包含硬體損耗、網路費用、稅金及其他成本。",
    breakEven: "每個付費小時的電費損益平衡費率（約）",
    noPaidHours: "不適用：沒有付費時數",
    paidHours: "假設付費時數",
  },
};

type FormCopy = {
  title: string; lead: string; labels: readonly string[];
  energy: string; cost: string; gross: string; net: string; error: string; connect: string;
};

export const calculatorForm: Record<Language, FormCopy> = {
  en: {
    title: "Provider costs and payouts",
    lead: "Enter your assumptions. Demand and rates are unknown. Power costs cover all online hours. Taxes and depreciation are excluded.",
    labels: ["Average wall power, W", "Hours online per day", "Days", "Electricity, €/kWh", "Paid share of online hours, %", "Payout per paid hour, €"],
    energy: "Energy", cost: "Power cost", gross: "Payouts", net: "After power costs",
    error: "Check inputs, hours (0–24), days (0–31) and share (0–100%).", connect: "Connect a device",
  },
  ru: {
    title: "Затраты и выплаты за период",
    lead: "Введите свои допущения. Спрос и ставка неизвестны. Электричество учитывается за всё время онлайн. Износ и налоги не включены.",
    labels: ["Средняя мощность из розетки, Вт", "Часов онлайн в сутки", "Дней", "Электричество, €/кВт·ч", "Доля оплаченных часов, %", "Выплата за оплаченный час, €"],
    energy: "Расход энергии", cost: "Электричество", gross: "Выплаты", net: "После электричества",
    error: "Проверьте значения, часы (0–24), дни (0–31) и долю (0–100%).", connect: "Подключить устройство",
  },
  uk: {
    title: "Витрати та виплати за період",
    lead: "Введіть свої припущення. Попит і ставка невідомі. Електроенергія враховується за весь час онлайн. Знос і податки не включено.",
    labels: ["Середня потужність із розетки, Вт", "Годин онлайн на добу", "Днів", "Електроенергія, €/кВт·год", "Частка оплачених годин, %", "Виплата за оплачену годину, €"],
    energy: "Споживання енергії", cost: "Електроенергія", gross: "Виплати", net: "Після витрат на електрику",
    error: "Перевірте значення, години (0–24), дні (0–31) та частку (0–100%).", connect: "Підключити пристрій",
  },
  de: {
    title: "Kosten und Vergütungen für Anbieter",
    lead: "Geben Sie Ihre Annahmen ein. Nachfrage und Vergütungssatz sind unbekannt. Die Stromkosten umfassen die gesamte Online-Zeit. Steuern und Abschreibung sind nicht enthalten.",
    labels: ["Durchschnittliche Leistungsaufnahme, W", "Online-Stunden pro Tag", "Tage", "Strom, €/kWh", "Bezahlter Anteil der Online-Zeit, %", "Vergütung je bezahlter Stunde, €"],
    energy: "Energie", cost: "Stromkosten", gross: "Vergütungen", net: "Nach Stromkosten",
    error: "Eingaben prüfen: Stunden (0–24), Tage (0–31) und Anteil (0–100 %).", connect: "Gerät verbinden",
  },
  "zh-Hant": {
    title: "運算資源提供者的成本與報酬",
    lead: "請輸入您的假設。需求及報酬費率未知。電費計入全部上線時間，不含稅金與折舊。",
    labels: ["平均插座耗電功率，W", "每日上線小時數", "天數", "電費，€/kWh", "上線時間中獲得報酬的比例，%", "每個付費小時的報酬，€"],
    energy: "耗電量", cost: "電費", gross: "報酬", net: "扣除電費後",
    error: "請檢查輸入：小時（0–24）、天數（0–31）及比例（0–100%）。", connect: "連接裝置",
  },
};
