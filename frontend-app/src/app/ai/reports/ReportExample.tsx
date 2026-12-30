import { reportExamples, reportSectionLabels, type ReportSlug } from "./reportExamples";

export function ReportExample({slug, ru}: {slug: ReportSlug; ru: boolean}) {
  const language = ru ? "ru" : "en";
  const sample = reportExamples[slug][language];
  const labels = reportSectionLabels[language];
  const t = (a: string, b: string) => ru ? a : b;
  return <details className="rounded-xl border border-[var(--border)] p-4">
    <summary className="cursor-pointer font-semibold text-emerald-400">{t("Бесплатный пример отчёта", "View free report example")}</summary>
    <div className="mt-4 grid min-w-0 gap-4 text-sm">
      <p className="text-[var(--text-muted)]">{t(
        "Редакционный пример на вымышленных данных. Не результат модели, не проверка реального сайта, не оплаченный заказ. Просмотр не отправляет исходные данные отчёта и не резервирует ACP.",
        "Editorial example using fictional data. Not model output, a live site check, or a paid order. Viewing it sends no report input and reserves no ACP."
      )}</p>
      <section className="rounded-lg bg-[var(--bg)] p-3">
        <h2 className="mb-2 font-semibold">{t("Пример исходных данных", "Example input")}</h2>
        <p className="whitespace-pre-wrap break-words">{sample.evidence}</p>
      </section>
      <h2 className="font-semibold">{t("Пример ожидаемой структуры", "Example deliverable structure")}</h2>
      {Object.entries(sample.sections).map(([key, value]) => <section key={key} className="rounded-lg border border-[var(--border)] p-3">
        <h3 className="mb-1 font-semibold">{labels[key as keyof typeof labels]}</h3>
        <p className="break-words">{value}</p>
      </section>)}
      <p>{t(
        "Перед заказом подготовьте собственные наблюдения с идентификаторами источников. После получения сверяйте каждое утверждение с этими данными. Три заполненных раздела подтверждают формат, но не достоверность выводов.",
        "Before ordering, prepare your own observations with source IDs. After delivery, check each claim against that evidence. Three completed sections establish report format, not factual accuracy."
      )}</p>
    </div>
  </details>;
}
