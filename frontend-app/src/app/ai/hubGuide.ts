import type { Language } from "@/locales/translations";

type HubGuide = {
  heading: string;
  reports: string;
  descriptions: readonly [string, string, string, string, string, string];
  checkTitle: string;
  checkBody: string;
  proof: string;
  pricing: string;
};

// Keep this route-specific content out of the global translation bundle.
export const hubGuide = {
  en: {
    heading: "Choose the AI tool for your task",
    reports: "Business reports · Quality & Sales",
    descriptions: [
      "Compare available model offers, published prices and terms. For a second opinion, compare models or plan a team before deciding whether to place an order.",
      "Prepare a focused quality or sales review from the evidence you supply. Read the report and its limitations before using it for a business decision.",
      "Choose a prepared workflow when you know the deliverable you need. Inspect required inputs, expected output and the quoted price before confirming execution.",
      "Build a workflow for a recurring process. Arrange steps, specify inputs, inspect the model terms and review each saved version before running it.",
      "Get guidance on a computer problem. Review any suggested commands yourself and never share passwords, private keys or confidential information in a public chat.",
      "Explore requirements and cost estimates for supplying compute resources. Device participation needs owner consent; availability, paid work and earnings are not guaranteed.",
    ],
    checkTitle: "Before you confirm a paid run",
    checkBody: "Use the free chat to explore an idea, inspect a workflow sample to understand the output, then check the current quote. A proof receipt records execution and payment evidence; it does not certify that the AI's conclusions are correct.",
    proof: "Learn what proof receipts show",
    pricing: "Review prices and terms",
  },
  ru: {
    heading: "Выберите инструмент ИИ для своей задачи",
    reports: "Бизнес-отчёты · Качество и продажи",
    descriptions: [
      "Сравните доступные предложения моделей, опубликованные цены и условия. Для второго мнения сравните ответы или спланируйте команду моделей до оформления заказа.",
      "Подготовьте целевой анализ качества или продаж по предоставленным материалам. Изучите отчёт и его ограничения, прежде чем принимать бизнес-решение.",
      "Выберите готовый процесс, если знаете, какой результат нужен. Проверьте необходимые входные данные, ожидаемый результат и цену перед подтверждением запуска.",
      "Создайте процесс для повторяющейся задачи. Настройте шаги и входные данные, проверьте условия моделей и каждую сохранённую версию перед запуском.",
      "Получите рекомендации по компьютерной проблеме. Самостоятельно проверяйте предложенные команды и не передавайте пароли, закрытые ключи или конфиденциальную информацию в публичном чате.",
      "Изучите требования и оцените расходы при предоставлении вычислительных ресурсов. Нужно согласие владельца устройства; доступность, оплачиваемая работа и доход не гарантированы.",
    ],
    checkTitle: "Перед подтверждением платного запуска",
    checkBody: "Используйте бесплатный чат для проверки идеи, изучите пример процесса и проверьте актуальную цену. Квитанция подтверждает запись выполнения и оплаты, но не гарантирует правильность выводов ИИ.",
    proof: "Что показывает квитанция выполнения",
    pricing: "Посмотреть цены и условия",
  },
  uk: {
    heading: "Оберіть інструмент ШІ для своєї задачі",
    reports: "Бізнес-звіти · Якість і продажі",
    descriptions: [
      "Порівняйте доступні пропозиції моделей, опубліковані ціни й умови. Для другої думки порівняйте відповіді або сплануйте команду моделей до замовлення.",
      "Підготуйте цільовий аналіз якості чи продажів за наданими матеріалами. Вивчіть звіт та його обмеження перед бізнес-рішенням.",
      "Оберіть готовий процес, якщо знаєте потрібний результат. Перевірте вхідні дані, очікуваний результат і ціну перед підтвердженням запуску.",
      "Створіть процес для повторюваної задачі. Налаштуйте кроки й вхідні дані, перевірте умови моделей і збережену версію перед запуском.",
      "Отримайте поради щодо проблеми з комп’ютером. Самостійно перевіряйте запропоновані команди та не передавайте паролі, приватні ключі чи конфіденційну інформацію в публічному чаті.",
      "Вивчіть вимоги й оцініть витрати на надання обчислювальних ресурсів. Потрібна згода власника пристрою; доступність, оплачувана робота та дохід не гарантовані.",
    ],
    checkTitle: "Перед підтвердженням платного запуску",
    checkBody: "Використайте безкоштовний чат для перевірки ідеї, перегляньте приклад процесу та перевірте актуальну ціну. Квитанція містить запис виконання й оплати, але не гарантує правильність висновків ШІ.",
    proof: "Що показує квитанція виконання",
    pricing: "Переглянути ціни та умови",
  },
  de: {
    heading: "Das passende KI-Werkzeug für Ihre Aufgabe",
    reports: "Geschäftsberichte · Qualität und Vertrieb",
    descriptions: [
      "Vergleichen Sie verfügbare Modellangebote, veröffentlichte Preise und Konditionen. Vergleichen Sie für eine zweite Meinung Antworten oder planen Sie ein Modellteam vor der Bestellung.",
      "Erstellen Sie eine gezielte Qualitäts- oder Vertriebsanalyse anhand Ihrer bereitgestellten Informationen. Prüfen Sie den Bericht und seine Grenzen vor einer Geschäftsentscheidung.",
      "Wählen Sie einen vorbereiteten Workflow, wenn Sie das benötigte Ergebnis kennen. Prüfen Sie Eingaben, erwartete Ergebnisse und den Angebotspreis, bevor Sie die Ausführung bestätigen.",
      "Erstellen Sie einen Workflow für wiederkehrende Aufgaben. Ordnen Sie die Schritte, definieren Sie Eingaben und prüfen Sie Modellkonditionen und gespeicherte Versionen vor dem Start.",
      "Erhalten Sie Hinweise bei Computerproblemen. Prüfen Sie vorgeschlagene Befehle selbst und geben Sie keine Passwörter, privaten Schlüssel oder vertraulichen Informationen in öffentlichen Chats ein.",
      "Informieren Sie sich über Voraussetzungen und Kosten für das Bereitstellen von Rechenleistung. Die Zustimmung des Geräteeigentümers ist nötig; Verfügbarkeit, bezahlte Arbeit und Einnahmen sind nicht garantiert.",
    ],
    checkTitle: "Vor der Bestätigung einer kostenpflichtigen Ausführung",
    checkBody: "Nutzen Sie den kostenlosen Chat, um eine Idee zu prüfen, sehen Sie sich ein Workflow-Beispiel an und prüfen Sie den aktuellen Preis. Ein Ausführungsbeleg dokumentiert Ausführung und Zahlung, garantiert aber keine sachliche Richtigkeit der KI-Antwort.",
    proof: "Was Ausführungsbelege zeigen",
    pricing: "Preise und Konditionen prüfen",
  },
  "zh-Hant": {
    heading: "選擇適合任務的 AI 工具",
    reports: "商業報告 · 品質與銷售",
    descriptions: [
      "比較可用的模型方案、公開價格與條款。需要第二意見時，先比較模型回答或規劃模型團隊，再決定是否下單。",
      "根據您提供的資料，準備針對品質或銷售的分析。作出商業決策之前，請審閱報告及其限制。",
      "如果已知道所需的交付成果，請選擇現成的工作流程。確認執行之前，檢查所需輸入、預期輸出與報價。",
      "為重複性任務建立工作流程。安排步驟、指定輸入，並在執行前檢查模型條款與已儲存的版本。",
      "取得電腦問題的處理建議。請自行核對建議的指令，勿在公開聊天中分享密碼、私鑰或機密資訊。",
      "了解提供運算資源的條件與成本估算。需要裝置擁有者同意；可用性、付費工作和收入均不受保證。",
    ],
    checkTitle: "確認付費執行之前",
    checkBody: "使用免費聊天探索想法，查看工作流程範例，並檢查目前報價。執行收據記錄執行與付款證據，但不保證 AI 結論正確。",
    proof: "了解執行收據的內容",
    pricing: "查看價格與條款",
  },
} satisfies Record<Language, HubGuide>;
