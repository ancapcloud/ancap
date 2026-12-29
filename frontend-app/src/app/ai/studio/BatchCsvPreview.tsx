"use client";
import type { Language } from "@/locales/translations";

export type CsvImportStatus = "ready" | "reading" | "invalid";
const copy = {
  en: { title:"CSV preview (local only)", note:"Review every cell before approving a paid batch. Data is kept in this editor and is not sent by importing or previewing.", reading:"Reading CSV. Paid manual and batch runs are disabled until import finishes.", invalid:"CSV could not be imported. Any previous rows remain visible but are not ready to run. Choose a valid CSV or clear it and confirm a manual run.", clear:"Clear CSV selection", row:"Row" },
  ru: { title:"Предпросмотр CSV (локально)", note:"Проверьте все ячейки перед подтверждением платного пакета. Импорт и просмотр не отправляют данные; они остаются в редакторе.", reading:"Чтение CSV. Платные ручные и пакетные запуски отключены до завершения импорта.", invalid:"Не удалось импортировать CSV. Прежние строки видны, но не готовы к запуску. Выберите корректный CSV или очистите выбор и подтвердите ручной запуск.", clear:"Очистить выбор CSV", row:"Строка" },
  uk: { title:"Попередній перегляд CSV (локально)", note:"Перевірте всі клітинки перед підтвердженням платного пакета. Імпорт і перегляд не надсилають дані; вони залишаються в редакторі.", reading:"Читання CSV. Платні ручні та пакетні запуски вимкнено до завершення імпорту.", invalid:"Не вдалося імпортувати CSV. Попередні рядки видимі, але не готові до запуску. Виберіть коректний CSV або очистіть вибір і підтвердьте ручний запуск.", clear:"Очистити вибір CSV", row:"Рядок" },
  de: { title:"CSV-Vorschau (nur lokal)", note:"Prüfen Sie jede Zelle, bevor Sie einen kostenpflichtigen Stapel bestätigen. Beim Import oder Anzeigen werden keine Daten gesendet; sie bleiben im Editor.", reading:"CSV wird gelesen. Kostenpflichtige manuelle und Stapelläufe sind bis zum Abschluss des Imports deaktiviert.", invalid:"CSV konnte nicht importiert werden. Frühere Zeilen bleiben sichtbar, können aber nicht ausgeführt werden. Wählen Sie eine gültige CSV oder löschen Sie die Auswahl und bestätigen Sie einen manuellen Lauf.", clear:"CSV-Auswahl löschen", row:"Zeile" },
  "zh-Hant": { title:"CSV 預覽（僅本機）", note:"確認付費批次前請檢查每個儲存格。匯入或預覽不會傳送資料，資料僅留在編輯器中。", reading:"正在讀取 CSV。匯入完成前停用付費手動和批次執行。", invalid:"無法匯入 CSV。先前的資料列仍可查看，但不能執行。請選擇有效 CSV，或清除選擇後確認手動執行。", clear:"清除 CSV 選擇", row:"列" },
} satisfies Record<Language, Record<string,string>>;

export function BatchCsvPreview({lang,rows,status,error,onClear,removeLabel}: {
  lang:Language;rows:Record<string,string>[];status:CsvImportStatus;error:string;onClear:()=>void;removeLabel:string;
}) {
  const c=copy[lang];
  const headers=Object.keys(rows[0] ?? {});
  if (!rows.length && status==="ready") return null;
  return <section id="studio-csv-preview" className="space-y-3 rounded-xl border border-[var(--border)] p-3">
    <h3 className="font-medium">{c.title}</h3>
    <p className="text-xs leading-6 text-[var(--text-muted)]">{c.note}</p>
    {status!=="ready" && <p role="status" className="text-sm break-words">{status==="reading"?c.reading:c.invalid}{status==="invalid"&&error?<> ({error})</>:null}</p>}
    {!!rows.length && <div className="max-h-96 max-w-full overflow-auto rounded-lg border border-[var(--border)]">
      <table className="w-full text-left text-xs" aria-label={c.title}>
        <thead><tr><th scope="col" className="border-b border-[var(--border)] p-2">{c.row}</th>
          {headers.map(header=><th key={header} scope="col" className="border-b border-[var(--border)] p-2 break-all">{header}</th>)}</tr></thead>
        <tbody>{rows.map((row,i)=><tr key={i}>
          <th scope="row" className="border-b border-[var(--border)] p-2">{i+1}</th>
          {headers.map(header=><td key={header} className="min-w-32 max-w-72 border-b border-[var(--border)] p-2 align-top whitespace-pre-wrap break-all">{row[header]}</td>)}
        </tr>)}</tbody>
      </table>
    </div>}
    <button type="button" className="rounded-xl border border-[var(--border)] px-3 py-2 text-sm" onClick={onClear}>
      {rows.length ? `${removeLabel} CSV (${rows.length})` : c.clear}
    </button>
  </section>;
}
