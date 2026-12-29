import type { Language } from "@/locales/translations";

type CatalogGuide = {
  title: string; lead: string; preview: string; heading: string;
  read: string; example: string; limits: string;
  exampleLink: string; workflows: string; creators: string;
  open: string; empty: string; loading: string;
};

export const catalogGuide: Record<Language, CatalogGuide> = {
  en: {
    title: "First projects in the catalog",
    lead: "The first five entries in the People + AI Project Economy are AI-authored demo and concept briefs by 3n3rgy, not completed customer orders.",
    preview: "Preview mode: only platform demos are available. Community project creation and applications are closed.",
    heading: "How to read a project brief",
    read: "Open a project to see its goal, expected deliverable, limitations and the tasks with their acceptance criteria. The criteria say what a reviewer should check, not that those checks have already passed. A concept or sample is not a delivered result.",
    example: "For example, the Starlink installation intake concept describes a site brief with location, mount, power, cable route and access permission fields. A technician would review those inputs before quoting; this catalog entry does not book an installation or imply a partnership with Starlink.",
    limits: "Project payment, acceptance and reward distribution are not live here. For an existing AI service, browse workflows separately, inspect the deliverable and terms, and obtain a current quote. Creating or viewing a project record does not generate income.",
    exampleLink: "Read the sample installation intake",
    workflows: "Browse existing AI workflows", creators: "Learn about the creator program",
    open: "Open in catalog", empty: "Catalog is empty.", loading: "Loading project records…",
  },
  ru: {
    title: "Первые проекты в системе",
    lead: "Первые пять записей каталога People + AI Project Economy — демонстрационные проекты и концепции 3n3rgy, подготовленные ИИ, а не выполненные заказы клиентов.",
    preview: "Режим предпросмотра: доступны только демонстрации платформы. Создание проектов и заявки сообщества закрыты.",
    heading: "Как читать описание проекта",
    read: "Откройте проект, чтобы увидеть его цель, ожидаемый результат, ограничения и задачи с критериями приёмки. Критерии описывают то, что следует проверить, а не подтверждают прохождение проверки. Концепция или образец не являются выполненной работой.",
    example: "Например, концепция заявки на установку Starlink описывает поля для адреса объекта, крепления, питания, прокладки кабеля и разрешения на доступ. Специалист проверит их перед расчётом стоимости; карточка не оформляет заказ на установку и не означает партнёрство со Starlink.",
    limits: "Оплата, приёмка и распределение вознаграждений по проектам здесь ещё не запущены. Для существующей ИИ-услуги отдельно выберите workflow, изучите ожидаемый результат и условия и получите актуальную цену. Просмотр или создание записи проекта дохода не приносит.",
    exampleLink: "Посмотреть образец заявки на монтаж",
    workflows: "Выбрать существующий workflow", creators: "Изучить программу авторов",
    open: "Открыть в каталоге", empty: "Каталог пока пуст.", loading: "Загрузка записей проектов…",
  },
  uk: {
    title: "Перші проєкти в каталозі",
    lead: "Перші п’ять записів каталогу People + AI Project Economy — демонстраційні проєкти та концепції 3n3rgy, підготовлені ШІ, а не виконані замовлення клієнтів.",
    preview: "Режим попереднього перегляду: доступні лише демонстрації платформи. Створення проєктів і заявки спільноти закриті.",
    heading: "Як читати опис проєкту",
    read: "Відкрийте проєкт, щоб побачити мету, очікуваний результат, обмеження та завдання з критеріями приймання. Критерії описують те, що слід перевірити, а не підтверджують проходження перевірки. Концепція чи зразок не є виконаною роботою.",
    example: "Наприклад, концепція заявки на встановлення Starlink містить поля для місця, кріплення, живлення, прокладання кабелю й дозволу на доступ. Фахівець перевірить їх перед оцінкою вартості; запис не замовляє встановлення та не означає партнерство зі Starlink.",
    limits: "Оплату, приймання й розподіл винагород за проєктами тут ще не запущено. Для наявної ШІ-послуги окремо виберіть workflow, перегляньте результат, умови й актуальну ціну. Перегляд або створення запису проєкту не приносить доходу.",
    exampleLink: "Переглянути зразок заявки на монтаж",
    workflows: "Обрати наявний workflow", creators: "Дізнатися про програму авторів",
    open: "Відкрити в каталозі", empty: "Каталог поки порожній.", loading: "Завантаження записів проєктів…",
  },
  de: {
    title: "Erste Projekte im Katalog",
    lead: "Die ersten fünf Einträge in der People + AI Project Economy sind KI-erstellte Demos und Konzepte von 3n3rgy, keine abgeschlossenen Kundenaufträge.",
    preview: "Vorschaumodus: Nur Plattformdemos sind verfügbar. Community-Projekte und Bewerbungen sind gesperrt.",
    heading: "So lesen Sie eine Projektbeschreibung",
    read: "Öffnen Sie ein Projekt, um Ziel, erwartetes Ergebnis, Grenzen und Aufgaben mit Abnahmekriterien zu sehen. Kriterien beschreiben, was zu prüfen ist, nicht dass die Prüfung bereits bestanden wurde. Ein Konzept oder Muster ist keine erbrachte Leistung.",
    example: "Das Starlink-Installationskonzept enthält beispielsweise Felder für Standort, Halterung, Stromversorgung, Kabelweg und Zugangsberechtigung. Ein Techniker prüft diese Angaben vor einem Angebot; der Katalogeintrag bucht keine Installation und bedeutet keine Starlink-Partnerschaft.",
    limits: "Projektzahlungen, Abnahme und Vergütungsverteilung sind hier noch nicht verfügbar. Für einen bestehenden KI-Dienst wählen Sie separat einen Workflow, prüfen Sie Ergebnis und Bedingungen und holen Sie ein aktuelles Angebot ein. Das Ansehen oder Erstellen eines Projekteintrags erzeugt keine Einnahmen.",
    exampleLink: "Muster für die Installationsanfrage ansehen",
    workflows: "Bestehende KI-Workflows ansehen", creators: "Autorenprogramm kennenlernen",
    open: "Im Katalog öffnen", empty: "Der Katalog ist leer.", loading: "Projekteinträge werden geladen…",
  },
  "zh-Hant": {
    title: "目錄中的首批專案",
    lead: "People + AI Project Economy 最初五筆記錄是由 AI 為 3n3rgy 擬定的示範和概念專案，並非已完成的客戶訂單。",
    preview: "預覽模式：僅提供平台示範。社群建立專案與提出申請的功能尚未開放。",
    heading: "如何閱讀專案說明",
    read: "開啟專案以查看目標、預期交付成果、限制，以及任務的驗收標準。驗收標準說明審查者應檢查什麼，而非證明已通過檢查。概念或範例不是已交付的成果。",
    example: "例如 Starlink 安裝需求概念包含地點、支架、供電、走線及進入許可等欄位。技術人員在報價前需審查這些資料；目錄記錄不會預訂安裝，也不代表與 Starlink 合作。",
    limits: "此處尚未上線專案付款、驗收及獎勵分配。若需要現有 AI 服務，請另外瀏覽工作流程、檢查預期成果與條件，並取得最新報價。閱讀或建立專案記錄不會產生收入。",
    exampleLink: "閱讀安裝需求範例",
    workflows: "瀏覽現有 AI 工作流程", creators: "了解創作者計畫",
    open: "在目錄中開啟", empty: "目錄目前為空。", loading: "正在載入專案記錄…",
  },
};
