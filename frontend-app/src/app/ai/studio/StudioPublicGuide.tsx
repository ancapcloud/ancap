import type { Language } from "@/locales/translations";
const info={
  en:{title:"What you can do in Workflow Studio",items:[
    ["Build a repeatable task","Choose steps, prepare inputs and define the expected output. Preview the plan and work on a versioned draft before publishing."],
    ["Check a result before repeating","Define literal quality criteria and rehearse them on a sample. Save a version for the next run. The checks help detect missing sections, not prove factual accuracy."],
    ["Keep spending under control","Review current model, provider and price terms before confirming a paid run. Recurring runs require an explicit schedule and spending cap. Draft inspection does not start a model."],
    ["Protect private work","Use only public inputs for external model requests. Private and Local options do not authorize forwarding data to a provider. Review the content before sharing a result or exported plan."],
  ]},
  ru:{title:"Что можно сделать в Workflow Studio",items:[
    ["Собрать повторяемую задачу","Выберите шаги, подготовьте входные данные и определите ожидаемый результат. Проверьте план и черновик версии перед публикацией."],
    ["Проверить результат до повтора","Задайте текстовые критерии качества и проверьте их на примере. Сохраните версию для следующего запуска. Проверки выявляют пропущенные разделы, но не доказывают истинность фактов."],
    ["Контролировать расходы","Перед платным запуском проверьте актуальные условия модели, поставщика и цены. Повторные запуски требуют явного расписания и лимита. Просмотр черновика не запускает модель."],
    ["Защитить личные данные","Для внешних запросов используйте только публичные данные. Режимы Private и Local не дают разрешения пересылать данные поставщику. Проверьте результат или экспорт перед передачей."],
  ]},
  uk:{title:"Що можна зробити у Workflow Studio",items:[
    ["Зібрати повторюване завдання","Виберіть кроки, підготуйте вхідні дані та визначте очікуваний результат. Перевірте план і чернетку версії перед публікацією."],
    ["Перевірити результат до повтору","Задайте текстові критерії та перевірте їх на зразку. Збережіть версію для наступного запуску. Перевірки виявляють відсутні розділи, але не доводять правдивість фактів."],
    ["Контролювати витрати","Перевірте модель, постачальника і ціну до платного запуску. Повторні запуски вимагають окремого розкладу та ліміту. Перегляд чернетки не запускає модель."],
    ["Захистити приватні дані","Для зовнішніх запитів використовуйте лише публічні дані. Режими Private і Local не дозволяють передавати дані постачальнику. Перевірте результат перед поширенням."],
  ]},
  de:{title:"Möglichkeiten in Workflow Studio",items:[
    ["Wiederholbare Aufgaben erstellen","Schritte und Eingaben definieren sowie erwartete Ergebnisse festlegen. Vor der Veröffentlichung den Plan und den Versionsentwurf prüfen."],
    ["Ergebnisse prüfen","Textkriterien an einem Beispiel erproben und die Version speichern. Die Prüfung kann fehlende Abschnitte erkennen, beweist aber keine sachliche Richtigkeit."],
    ["Ausgaben kontrollieren","Modell, Anbieter und Preis vor dem kostenpflichtigen Lauf prüfen. Wiederholungen benötigen Zeitplan und Ausgabenlimit. Die Vorschau startet kein Modell."],
    ["Private Daten schützen","Für externe Anfragen nur öffentliche Daten verwenden. Private und Local erlauben keine Übermittlung an einen Anbieter. Ergebnisse und Exporte vor der Weitergabe prüfen."],
  ]},
  "zh-Hant":{title:"Workflow Studio 的用途",items:[
    ["建立可重複任務","選擇步驟、準備輸入並定義預期輸出。發布前預覽方案並編輯版本草稿。"],
    ["重複前檢查結果","在樣本上測試文字品質條件並儲存版本。此檢查可發現缺少的段落，但不能證明事實正確。"],
    ["控制支出","付費前檢查目前模型、供應商及價格。定期執行需明確排程與支出上限。預覽草稿不會啟動模型。"],
    ["保護私人資料","外部請求只使用公開資料。Private 與 Local 不授權把資料轉交供應商。分享結果或匯出方案前先檢查。"],
  ]},
} satisfies Record<Language,{title:string;items:string[][]}>;
export function StudioPublicGuide({lang}:{lang:Language}){
  const c=info[lang];
  return <section className="mx-auto max-w-6xl px-4 pb-12 text-[var(--text)]">
    <h2 className="text-2xl font-semibold">{c.title}</h2>
    <div className="mt-4 grid gap-4 sm:grid-cols-2">{c.items.map(([title,body])=><article key={title} className="rounded-xl border border-[var(--border)] p-4"><h3 className="font-semibold">{title}</h3><p className="mt-2 text-sm leading-6 text-[var(--text-muted)]">{body}</p></article>)}</div>
  </section>;
}
