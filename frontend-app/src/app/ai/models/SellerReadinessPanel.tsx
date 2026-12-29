import { useLanguage } from "@/components/LanguageProvider";
import { sellerAvailability, timestamp, type SellerSnapshot } from "./sellerAvailability";

const copy = {
  en: { title: "Sales readiness snapshot", private: "Not in the public catalogue: private offer.", failed: "Not in the public catalogue: the last connection check failed.", expired: "Not in the public catalogue: the 24-hour check expired.", disabled: "Published for estimates only: paid calls are disabled on the platform.", noConsent: "Published for estimates only: no current permission for paid calls.", exhausted: "Published for estimates only: no permitted calls remaining.", ready: "Published with permission and remaining calls at the time of this snapshot.", unknown: "Readiness cannot be determined from the available information.", unavailable: "Refresh to see the current listing snapshot.", checked: "Last connection check", expires: "24-hour check ends", calls: "Permitted calls remaining", received: "Snapshot received", note: "This is not a live connectivity or purchase check. Refresh reads status without calling the provider. The separate check and publish buttons may incur charges." },
  ru: { title: "Готовность к продаже", private: "Нет в публичном каталоге: частное предложение.", failed: "Нет в публичном каталоге: последняя проверка подключения не прошла.", expired: "Нет в публичном каталоге: срок проверки (24 часа) истёк.", disabled: "Опубликовано только для расчёта: платные вызовы отключены на платформе.", noConsent: "Опубликовано только для расчёта: нет действующего разрешения на платные вызовы.", exhausted: "Опубликовано только для расчёта: разрешённые вызовы исчерпаны.", ready: "На момент снимка опубликовано, есть разрешение и остаток вызовов.", unknown: "По имеющимся данным определить готовность нельзя.", unavailable: "Обновите данные, чтобы увидеть состояние предложения.", checked: "Последняя проверка подключения", expires: "Окончание проверки (24 часа)", calls: "Остаток разрешённых вызовов", received: "Снимок получен", note: "Это не проверка подключения в реальном времени и не гарантия покупки. Обновление читает состояние без вызова провайдера. Отдельные кнопки проверки и публикации могут повлечь расходы." },
  uk: { title: "Готовність до продажу", private: "Немає в публічному каталозі: приватна пропозиція.", failed: "Немає в публічному каталозі: остання перевірка підключення не пройшла.", expired: "Немає в публічному каталозі: строк перевірки (24 години) минув.", disabled: "Опубліковано лише для розрахунку: платні виклики вимкнено на платформі.", noConsent: "Опубліковано лише для розрахунку: немає чинного дозволу на платні виклики.", exhausted: "Опубліковано лише для розрахунку: дозволені виклики вичерпано.", ready: "На момент знімка опубліковано, є дозвіл і залишок викликів.", unknown: "За наявними даними готовність визначити неможливо.", unavailable: "Оновіть дані, щоб побачити стан пропозиції.", checked: "Остання перевірка підключення", expires: "Кінець перевірки (24 години)", calls: "Залишок дозволених викликів", received: "Знімок отримано", note: "Це не перевірка підключення в реальному часі чи гарантія купівлі. Оновлення читає стан без виклику провайдера. Окремі кнопки перевірки й публікації можуть коштувати грошей." },
  de: { title: "Momentaufnahme der Verkaufsbereitschaft", private: "Nicht im öffentlichen Katalog: privates Angebot.", failed: "Nicht im öffentlichen Katalog: letzte Verbindungsprüfung fehlgeschlagen.", expired: "Nicht im öffentlichen Katalog: 24-Stunden-Prüfung abgelaufen.", disabled: "Nur für Preisberechnungen veröffentlicht: bezahlte Aufrufe sind plattformseitig deaktiviert.", noConsent: "Nur für Preisberechnungen veröffentlicht: keine aktuelle Freigabe für bezahlte Aufrufe.", exhausted: "Nur für Preisberechnungen veröffentlicht: keine freigegebenen Aufrufe mehr.", ready: "Zum Zeitpunkt der Momentaufnahme veröffentlicht, freigegeben und mit verbleibenden Aufrufen.", unknown: "Die Bereitschaft lässt sich anhand der verfügbaren Daten nicht bestimmen.", unavailable: "Aktualisieren, um den aktuellen Angebotsstatus zu sehen.", checked: "Letzte Verbindungsprüfung", expires: "Ende der 24-Stunden-Prüfung", calls: "Verbleibende freigegebene Aufrufe", received: "Momentaufnahme erhalten", note: "Keine Live-Verbindungsprüfung oder Kaufgarantie. Aktualisieren liest den Status ohne Anbieteraufruf. Die separaten Prüf- und Veröffentlichungsschaltflächen können Kosten verursachen." },
  "zh-Hant": { title: "銷售準備狀態快照", private: "未列入公開目錄：私人方案。", failed: "未列入公開目錄：上次連線測試失敗。", expired: "未列入公開目錄：24 小時測試有效期已過。", disabled: "僅公開供估價：平台已停用付費呼叫。", noConsent: "僅公開供估價：目前無付費呼叫授權。", exhausted: "僅公開供估價：授權呼叫已用盡。", ready: "快照當時已公開、有授權且有剩餘呼叫。", unknown: "無法根據現有資料判定準備狀態。", unavailable: "請重新整理以查看目前方案狀態。", checked: "上次連線測試", expires: "24 小時測試有效期結束", calls: "剩餘授權呼叫", received: "收到快照", note: "這不是即時連線測試或購買保證。重新整理只讀取狀態，不呼叫供應商。獨立的測試及發布按鈕可能產生費用。" },
} as const;

export function SellerAvailabilityPanel({ row, receivedAt }: { row: SellerSnapshot; receivedAt: number | null }) {
  const { lang } = useLanguage();
  const c = copy[lang];
  const checked = timestamp(row.checked_at);
  const expires = checked === null ? null : checked + 24 * 60 * 60 * 1000;
  const date = (value: number) => new Date(value).toLocaleString(lang, { timeZoneName: "short" });
  return <div className="space-y-1 rounded-xl border border-[var(--border)] p-3 text-sm" aria-label={c.title}>
    <h3 className="font-semibold">{c.title}</h3>
    {receivedAt === null ? <p>{c.unavailable}</p> : <>
      <p>{c[sellerAvailability(row)]}</p>
      <dl className="text-[var(--text-muted)]">
        <div><dt>{c.received}</dt><dd>{date(receivedAt)}</dd></div>
        {checked !== null && <div><dt>{c.checked}</dt><dd>{date(checked)}</dd></div>}
        {expires !== null && ["published", "verified", "expired"].includes(row.status) && <div><dt>{c.expires}</dt><dd>{date(expires)}</dd></div>}
        {Number.isSafeInteger(row.calls_left) && row.calls_left! >= 0 && <div><dt>{c.calls}</dt><dd>{row.calls_left}</dd></div>}
      </dl>
    </>}
    <p className="text-xs text-[var(--text-muted)]">{c.note}</p>
  </div>;
}
