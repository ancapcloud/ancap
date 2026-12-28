"use client";
import {useLanguage} from "@/components/LanguageProvider";
import {compareSavedDefinitions} from "./savedVersionDiff";
type Revision={version:number;definition:unknown};
const copy={
  en:{title:"Compare saved versions",published:"Published version",selected:"Selected version",note:"Read-only comparison of saved definitions, not unsaved editor changes. Step differences are positional. No input values or connection IDs are displayed.",same:"Unchanged",changed:"Changed",unknown:"Not compared",added:"Added",removed:"Removed",step:"Step",template:"Template",model:"Model binding",inputs:"Inputs",
    sections:{name:"Name",project_id:"Project",inputs:"Workflow inputs",coin_ids:"Assets",require_review:"Review requirement",connection_ids:"Delivery connections",provider_connection_id:"Provider connection",test_cases:"Test cases",steps:"Steps",other:"Other settings"}},
  ru:{title:"Сравнить сохранённые версии",published:"Опубликованная версия",selected:"Выбранная версия",note:"Сравнение только сохранённых определений, без несохранённых правок редактора. Шаги сравниваются по позиции. Значения входных данных и ID подключений не отображаются.",same:"Без изменений",changed:"Изменено",unknown:"Не сравнивалось",added:"Добавлен",removed:"Удалён",step:"Шаг",template:"Шаблон",model:"Привязка модели",inputs:"Входные данные",
    sections:{name:"Название",project_id:"Проект",inputs:"Входные данные Workflow",coin_ids:"Активы",require_review:"Приёмка",connection_ids:"Подключения доставки",provider_connection_id:"Подключение провайдера",test_cases:"Тесты",steps:"Шаги",other:"Другие настройки"}},
  uk:{title:"Порівняти збережені версії",published:"Опублікована версія",selected:"Вибрана версія",note:"Порівнюються лише збережені визначення, а не незбережені правки редактора. Кроки порівнюються за позицією. Значення вхідних даних та ID підключень не показуються.",same:"Без змін",changed:"Змінено",unknown:"Не порівнювалось",added:"Додано",removed:"Видалено",step:"Крок",template:"Шаблон",model:"Прив’язка моделі",inputs:"Вхідні дані",
    sections:{name:"Назва",project_id:"Проєкт",inputs:"Вхідні дані Workflow",coin_ids:"Активи",require_review:"Приймання",connection_ids:"Підключення доставки",provider_connection_id:"Підключення провайдера",test_cases:"Тести",steps:"Кроки",other:"Інші налаштування"}},
  de:{title:"Gespeicherte Versionen vergleichen",published:"Veröffentlichte Version",selected:"Ausgewählte Version",note:"Nur gespeicherte Definitionen, keine ungespeicherten Bearbeitungen. Schritte werden nach Position verglichen. Eingabewerte und Verbindungs-IDs werden nicht angezeigt.",same:"Unverändert",changed:"Geändert",unknown:"Nicht verglichen",added:"Hinzugefügt",removed:"Entfernt",step:"Schritt",template:"Vorlage",model:"Modellbindung",inputs:"Eingaben",
    sections:{name:"Name",project_id:"Projekt",inputs:"Workflow-Eingaben",coin_ids:"Assets",require_review:"Prüfpflicht",connection_ids:"Lieferverbindungen",provider_connection_id:"Anbieterverbindung",test_cases:"Testfälle",steps:"Schritte",other:"Weitere Einstellungen"}},
  "zh-Hant":{title:"比較已儲存版本",published:"已發布版本",selected:"所選版本",note:"僅比較已儲存的定義，不包含尚未儲存的編輯。依步驟位置比較。不顯示輸入值或連線 ID。",same:"未變更",changed:"已變更",unknown:"未比較",added:"新增",removed:"移除",step:"步驟",template:"範本",model:"模型綁定",inputs:"輸入",
    sections:{name:"名稱",project_id:"專案",inputs:"Workflow 輸入",coin_ids:"資產",require_review:"審核要求",connection_ids:"傳送連線",provider_connection_id:"供應商連線",test_cases:"測試案例",steps:"步驟",other:"其他設定"}},
} as const;

export function VersionComparison({published,selected}:{published:Revision;selected:Revision}){
  const {lang}=useLanguage(),t=copy[lang];
  const comparison=compareSavedDefinitions(published.definition,selected.definition);
  return <details className="min-w-0 rounded-xl border border-[var(--border)] p-3" id="studio-version-comparison">
    <summary className="cursor-pointer font-semibold">{t.title}</summary>
    <p className="mt-2 text-sm">{t.published} {published.version} → {t.selected} {selected.version}</p>
    <p className="my-2 text-xs text-[var(--text-muted)]">{t.note}</p>
    {!comparison?<p>{t.unknown}</p>:<>
      <ul className="grid gap-1 text-sm">
        {comparison.rows.map(row=><li key={row.section}>{t.sections[row.section]} · {t[row.status]}</li>)}
      </ul>
      <ul className="mt-3 grid gap-2 text-sm">
        {comparison.steps.map(step=><li key={step.position} className="rounded-lg border border-[var(--border)] p-2">
          <p className="font-medium">{t.step} {step.position} · {t[step.status]}</p>
          {step.template&&<p>{t.template} · {t[step.template]} · {t.inputs} · {t[step.inputs!]} · {t.model} · {t[step.model!]}</p>}
        </li>)}
      </ul>
    </>}
  </details>;
}
