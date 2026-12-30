import Link from "next/link";
import { reportReceiptSnapshot } from "./reportReceipt";

export function ReportReceipt({run, ownerId, ru}: {run: unknown; ownerId: string; ru: boolean}) {
  const t = (a: string, b: string) => ru ? a : b;
  const receipt = reportReceiptSnapshot(run, ownerId);
  const unknown = t("Не указано", "Not recorded");
  if (!receipt) return <p className="text-sm text-[var(--text-muted)]">{t(
    "Квитанция этого заказа недоступна для текущего аккаунта.",
    "This receipt is not available for the current account."
  )}</p>;

  const payment = {
    captured: t("Списано из резерва", "Captured from reservation"),
    refunded: t("Возврат ACP", "Refunded ACP"),
    reserved: t("Зарезервировано", "Reserved, not captured"),
  };
  const modelStates = {
    succeeded: t("Модель ответила", "Model returned a response"),
    failed: t("Ошибка модели", "Model failed"),
    fallback: t("Ответ по шаблону", "Template fallback"),
    disabled: t("Модель отключена", "Model disabled"),
    compliance_locked: t("Вызов ограничен", "Model call restricted"),
  };
  const rows = [
    [t("Статус списания ACP", "ACP payment status"), receipt.payment ? payment[receipt.payment] : unknown],
    [t("Сумма по записи платежа", "Recorded payment amount"), receipt.paymentAmount ? receipt.paymentAmount + " ACP" : unknown],
    [t("Время исполнения (UTC)", "Execution time (UTC)"), receipt.executedAt ?? unknown],
    [t("Провайдер", "Provider"), receipt.provider ?? unknown],
    [t("Модель", "Model"), receipt.model ?? unknown],
    [t("Статус вызова модели", "Model call status"), receipt.modelStatus ? modelStates[receipt.modelStatus] : unknown],
    [t("Подстановка шаблона", "Template fallback used"), receipt.templateFallback === null ? unknown : receipt.templateFallback ? t("Да", "Yes") : t("Нет", "No")],
    [t("SHA-256 записи входных данных", "Input record SHA-256"), receipt.inputHash ?? unknown],
    ...(receipt.status === "completed" ? [[t("SHA-256 записи результата", "Result record SHA-256"), receipt.resultHash ?? unknown]] : []),
  ];

  return <section aria-label={t("Квитанция заказа", "Order receipt")} className="grid min-w-0 gap-3 rounded-xl border border-[var(--border)] p-4 text-sm">
    <h2 className="font-semibold">{t("Квитанция заказа", "Order receipt")}</h2>
    <p>{t("Сведения из записи ANCAP, не независимая проверка.", "Recorded by ANCAP, not independently verified.")}</p>
    <dl className="grid gap-3 sm:grid-cols-2">
      {rows.map(([label, value]) => <div key={label} className="min-w-0">
        <dt className="text-[var(--text-muted)]">{label}</dt>
        <dd className="break-all font-medium">{value}</dd>
      </div>)}
    </dl>
    {receipt.status !== "completed" && <p>{t(
      "Готовый отчёт не выдан. Даже успешный ответ модели не означает, что отчёт прошёл проверку формата.",
      "No completed report was delivered. A successful model response alone does not establish that the report passed format checks."
    )}</p>}
    {receipt.status === "failed" && <div role="status" className="grid gap-2 rounded-lg border border-[var(--border)] p-3">
      <p className="font-semibold">{t("Причина сбоя", "Why the report failed")}</p>
      <p>{receipt.failureReason === "report_result_invalid"
        ? t("Модель ответила, но результат не прошёл обязательную проверку структуры отчёта. Отчёт не выдан.",
            "The model responded, but the result failed the required report format checks. No report was delivered.")
        : receipt.failureReason === "report_model_unavailable"
          ? t("Не удалось получить пригодный ответ модели. Ответ по шаблону не заменяет платный отчёт.",
              "No usable model response was available. A template fallback cannot replace a paid report.")
          : t("Точная причина сбоя не подтверждена в записи заказа.", "The exact failure reason is not confirmed in this order record.")}</p>
      <p>{receipt.payment === "refunded"
        ? t("Возврат ACP записан в квитанции. Если хотите повторить попытку, создайте новый отчёт и отдельно подтвердите оплату.",
            "The receipt records an ACP refund. If you choose to try again, create a new report and separately approve payment.")
        : t("Возврат ACP не подтверждён этой квитанцией. Сначала загрузите статус заказа; если возврат всё ещё не указан, обратитесь в поддержку с номером заказа. Не оплачивайте повторно до уточнения.",
            "This receipt does not confirm an ACP refund. Load the order status first; if a refund is still not recorded, contact support with the order ID. Do not pay again until clarified.")}</p>
    </div>}
    <p>{t(
      "Хеши относятся к JSON-записям входных данных и результата (если он выдан), а не к распечатке или PDF. Они не подтверждают правильность выводов, независимую проверку или оплату вне ANCAP.",
      "Hashes refer to the input and result JSON records (when delivered), not a printout or PDF. They do not prove factual accuracy, independent verification or payment outside ANCAP."
    )}</p>
    <Link className="underline" href={"/ai/runs/" + encodeURIComponent(receipt.id)}>{t("Открыть детали заказа в своём аккаунте", "Open private run details")}</Link>
  </section>;
}
