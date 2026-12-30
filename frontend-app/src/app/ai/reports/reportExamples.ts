// Editorial examples, not provider output or a completed order. Keep the
// three section keys aligned with app/services/agency_reports.py.
export const reportExamples = {
  "agency-cart-review": {
    en: {
      evidence: "[T1] Demo cart, 360×800: after Add to cart, the item appeared, but the Checkout button was outside the viewport.\n[T2] Same demo, 1366×768: Checkout opened the shipping form.\n[T3] Demo, 390×844: third-party scripts blocked by test policy; result inconclusive. No payment attempted.",
      sections: {
        findings: "[T1] Mobile checkout handoff is obstructed at 360×800; [T2] desktop handoff succeeded. [T3] is inconclusive, not a confirmed failure.",
        risks: "The obstruction in [T1] may prevent a shopper from reaching checkout. The observations do not establish lost sales, a payment fault, or behavior on a physical phone.",
        retest: "At 360×800, add the same demo item and confirm Checkout is visible and opens the shipping form. Repeat [T3] on an authorized staging configuration. Record the viewport and outcome; stop before payment.",
      },
    },
    ru: {
      evidence: "[T1] Тестовая корзина, 360×800: товар добавлен, но кнопка оформления осталась за пределами экрана.\n[T2] Та же корзина, 1366×768: кнопка открыла форму доставки.\n[T3] 390×844: сторонние скрипты заблокированы правилами теста; результат не определён. Оплата не запускалась.",
      sections: {
        findings: "[T1] Переход к оформлению затруднён при 360×800; [T2] на широком экране переход сработал. [T3] не подтверждает сбой.",
        risks: "Проблема [T1] может помешать покупателю перейти к оформлению. Данные не подтверждают потерю продаж, сбой оплаты или поведение на реальном телефоне.",
        retest: "При 360×800 добавьте тот же тестовый товар и проверьте видимость кнопки и открытие формы доставки. Повторите [T3] на разрешённом тестовом стенде. Зафиксируйте размер экрана и результат; остановитесь до оплаты.",
      },
    },
  },
  "agency-lead-review": {
    en: {
      evidence: "Company: installs office Wi-Fi within 50 km; does not do electrical wiring.\n[L1] Fictional request A: office networking, 12 km, deadline 20 Jan, budget unknown.\n[L2] Fictional request B: office networking, 70 km, deadline 25 Jan.\n[L3] Fictional request C: electrical wiring, 8 km, deadline unknown.",
      sections: {
        ranking: "[L1] First to qualify: service and distance match. [L2] Exclude under the 50 km limit. [L3] Exclude because electrical wiring is outside the stated service.",
        unknowns: "[L1] Confirm that the request is still open, the budget, number of access points and any site restrictions. Confirm the year and deadline with the source; availability is not verified.",
        draft: "Unsent draft for [L1]: Hello, we install office Wi-Fi and would like to clarify the number of rooms, target coverage, budget and intended completion date. Could you confirm whether the request is still open?",
      },
    },
    ru: {
      evidence: "Компания: настройка офисного Wi-Fi в радиусе 50 км; электромонтаж не выполняет.\n[L1] Вымышленная заявка A: офисная сеть, 12 км, срок 20 января, бюджет неизвестен.\n[L2] Вымышленная заявка B: офисная сеть, 70 км, срок 25 января.\n[L3] Вымышленная заявка C: электромонтаж, 8 км, срок неизвестен.",
      sections: {
        ranking: "[L1] Уточнить первым: услуга и расстояние подходят. [L2] Исключить из-за ограничения 50 км. [L3] Исключить: электромонтаж не входит в перечень услуг.",
        unknowns: "[L1] Уточнить актуальность заявки, бюджет, число точек доступа и ограничения объекта. Подтвердить год и срок по первоисточнику; доступность заявки не проверялась.",
        draft: "Неотправленный черновик для [L1]: Здравствуйте! Мы занимаемся настройкой офисного Wi-Fi. Подскажите, пожалуйста, сколько помещений нужно покрыть, какие требования к сети, бюджет и желаемый срок? Заявка ещё актуальна?",
      },
    },
  },
} as const;

export const reportSectionLabels = {
  en: {findings: "Findings", risks: "Risks", retest: "Retest steps", ranking: "Lead ranking", unknowns: "Missing facts", draft: "Unsent draft"},
  ru: {findings: "Наблюдения", risks: "Риски", retest: "Повторная проверка", ranking: "Приоритеты", unknowns: "Недостающие сведения", draft: "Неотправленный черновик"},
} as const;

export type ReportSlug = keyof typeof reportExamples;
