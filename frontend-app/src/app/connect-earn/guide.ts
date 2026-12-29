import type { Language } from "@/locales/translations";

type Guide = { heading: string; steps: readonly [string, string, string]; calculator: string };

export const providerGuide: Record<Language, Guide> = {
  en: {
    heading: "Before you connect a device",
    steps: [
      "Estimate your electricity expenses first. An online device may receive no eligible work; a listed model price does not predict the number of tasks or the amount you will earn.",
      "Sign in and read the device and reward terms. Only after giving recorded consent, use the setup command for your computer's operating system, or the phone pairing flow on a supported phone. Check that the device appears in your node list.",
      "Set limits on CPU, reserved memory and optional working hours where supported. Pause or leave when you need the device for yourself. A browser phone connection is not a local AI model, and joining several devices does not guarantee a larger combined model. Review recorded ACP separately from hypothetical electricity costs.",
    ],
    calculator: "Estimate electricity costs and break-even",
  },
  ru: {
    heading: "Перед подключением устройства",
    steps: [
      "Сначала оцените расходы на электричество. Устройство онлайн может не получить подходящих задач; цена модели в каталоге не предсказывает число задач или ваш доход.",
      "Войдите и изучите условия работы устройства и вознаграждений. Только после записи согласия используйте команду для операционной системы компьютера или подключение с поддерживаемого телефона. Убедитесь, что устройство появилось в списке узлов.",
      "Установите лимиты CPU, резерв памяти и часы работы там, где это поддерживается. При необходимости приостановите участие или отключите устройство. Подключение телефона через браузер не запускает локальную модель, а несколько устройств не гарантируют объединение в более крупную модель. Сравнивайте записанные ACP с условными расходами на электричество отдельно.",
    ],
    calculator: "Оценить затраты и окупаемость электричества",
  },
  uk: {
    heading: "Перед підключенням пристрою",
    steps: [
      "Спочатку оцініть витрати на електроенергію. Пристрій онлайн може не отримати відповідних завдань; ціна моделі в каталозі не прогнозує кількість завдань або ваш дохід.",
      "Увійдіть та прочитайте умови участі пристрою і винагород. Лише після записаної згоди використайте команду для ОС комп’ютера або підключення з підтримуваного телефона. Перевірте, що пристрій є у списку вузлів.",
      "Встановіть обмеження CPU, резерв пам’яті та години роботи там, де це підтримується. За потреби призупиніть участь або відключіть пристрій. Підключення телефона через браузер не запускає локальну модель, а кілька пристроїв не гарантують об’єднання в більшу модель. Окремо оцінюйте записані ACP та умовні витрати на електрику.",
    ],
    calculator: "Оцінити витрати й окупність електроенергії",
  },
  de: {
    heading: "Vor dem Verbinden eines Geräts",
    steps: [
      "Schätzen Sie zuerst Ihre Stromkosten. Ein Online-Gerät erhält möglicherweise keine geeigneten Aufgaben; ein gelisteter Modellpreis sagt weder die Auftragszahl noch Ihre Einnahmen voraus.",
      "Melden Sie sich an und lesen Sie die Geräte- und Vergütungsbedingungen. Nutzen Sie erst nach erfasster Zustimmung den Einrichtungsbefehl für das Betriebssystem Ihres Computers oder die Kopplung auf einem unterstützten Telefon. Prüfen Sie, ob das Gerät in Ihrer Knotenliste erscheint.",
      "Legen Sie CPU-Grenzen, reservierten Arbeitsspeicher und optionale Nutzungszeiten fest, soweit unterstützt. Pausieren oder beenden Sie die Teilnahme bei Eigenbedarf. Die Telefonverbindung im Browser startet kein lokales KI-Modell; mehrere Geräte garantieren kein größeres gemeinsames Modell. Betrachten Sie erfasste ACP getrennt von hypothetischen Stromkosten.",
    ],
    calculator: "Stromkosten und Kostendeckung schätzen",
  },
  "zh-Hant": {
    heading: "連接裝置之前",
    steps: [
      "先估算電費。上線裝置可能收不到符合條件的任務；市集的模型報價無法預測任務數量或您的收入。",
      "登入並閱讀裝置參與及獎勵條款。只有記錄同意後，才使用適合電腦作業系統的安裝指令，或在支援的手機上進行配對。確認裝置出現在節點清單中。",
      "在支援的情況下設定 CPU 使用上限、保留記憶體及選擇性工作時段。需要自行使用裝置時可暫停或退出。瀏覽器手機連線不會執行本機 AI 模型，多部裝置也不保證合併成更大型的模型。請分開檢視已記錄的 ACP 和假設電費。",
    ],
    calculator: "估算電費及損益平衡",
  },
};
