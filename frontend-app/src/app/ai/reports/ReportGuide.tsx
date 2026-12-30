import Link from "next/link";

// The two buyer use cases are visible in the initial response, even without
// authentication, an available model catalogue, or a selected sample.
export function ReportGuide({ru}: {ru:boolean}) {
  const t = (a:string, b:string) => ru ? a : b;
  return <section aria-labelledby="report-guide" className="mt-8 space-y-5 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
    <h2 id="report-guide" className="text-xl font-semibold">{t("Два способа использовать отчёты в бизнесе", "Two ways to use business reports")}</h2>
    <div className="grid gap-5 sm:grid-cols-2">
      <article className="space-y-2">
        <h3 className="font-semibold">{t("Разбор оформления заказа", "Checkout quality review")}</h3>
        <p>{t("Для интернет-магазинов и веб-студий: соберите наблюдения о корзине на мобильном и настольном экранах, ожидаемое поведение и фактический сбой. Добавьте идентификаторы наблюдений. Отчёт выделит проблемы, риски и шаги повторной проверки.", "For online stores and web agencies: collect cart observations on mobile and desktop, the expected behavior and the actual failure. Label each observation. The report organizes findings, risks and concrete retest steps.")}</p>
        <p>{t("ANCAP не посещает ваш магазин, не проверяет физическое устройство и не оформляет заказ.", "ANCAP does not visit your shop, test a physical device or place an order.")}</p>
      </article>
      <article className="space-y-2">
        <h3 className="font-semibold">{t("Оценка возможностей продаж", "Sales lead assessment")}</h3>
        <p>{t("Для поставщиков услуг: опишите регион, услуги и ограничения, затем добавьте найденные вами заявки с источниками, сроками и исключениями. Отчёт поможет ранжировать подходящие варианты, собрать недостающие вопросы и подготовить черновик ответа.", "For service providers: describe your service area, offering and constraints, then supply opportunities you found, with source references, deadlines and exclusions. The report ranks potential fits, lists missing facts and prepares an unsent reply draft.")}</p>
        <p>{t("ANCAP не ищет контакты в интернете и не отправляет письма; сверяйте сведения с первоисточниками.", "ANCAP does not search for contacts or send emails; verify information against the original sources.")}</p>
      </article>
    </div>
    <h3 className="font-semibold">{t("Перед оплатой и после выдачи", "Before payment and after delivery")}</h3>
    <ol className="list-decimal space-y-1 pl-5 text-sm">
      <li>{t("Выберите услугу выше и откройте бесплатный пример на вымышленных данных.", "Choose a service above and inspect its free fictional example.")}</li>
      <li>{t("Войдите, вставьте свои разрешённые открытые сведения без секретов и персональных данных, проверьте цену разового заказа.", "Sign in, supply authorized public evidence without secrets or personal data, and review the one-off quote.")}</li>
      <li>{t("Подтвердите резерв и обработку моделью только если согласны; при недоступности модели или неполном формате резерв возвращается.", "Approve the reservation and model processing only if you agree. Model failure or incomplete report format releases the reservation.")}</li>
      <li>{t("Проверьте выводы и квитанцию. При необходимости откройте сохранённый заказ в истории и загрузите статус без повторной оплаты.", "Review the conclusions and receipt. Later, open the existing order from your history and load its status without paying again.")}</li>
    </ol>
    <p className="text-sm text-[var(--text-muted)]">{t("Квитанция относится к записи выполнения, а не к независимому подтверждению точности. Примеры не являются результатами заказов клиентов.", "The receipt describes the execution record, not independently verified accuracy. Examples are not customer orders.")}</p>
    <div className="flex flex-wrap gap-4 text-sm underline">
      <Link href="/ai/workflows">{t("Другие процессы ИИ", "Other AI workflows")}</Link>
      <Link href="/proof-center">{t("Что показывает квитанция", "What a receipt shows")}</Link>
    </div>
  </section>;
}
