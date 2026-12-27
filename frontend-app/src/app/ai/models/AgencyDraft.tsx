import { useState } from "react";
import { agencySteps, type Role } from "./agencySteps";

type Props = { ru: boolean; disabled: boolean; apply: (draft: string[]) => boolean };

export function AgencyDraft({ ru, disabled, apply }: Props) {
  const [role, choose] = useState<Role>("quality");
  const [inputs, update] = useState({ quality: "", sales: "" });
  const input = inputs[role];
  const draft = agencySteps(role, input, ru);
  const quality = role === "quality";
  return (
    <fieldset disabled={disabled} className="grid gap-3 rounded-xl border border-emerald-500/30 p-4">
      <legend className="px-2 font-semibold">{ru ? "ИИ-сотрудники · пилот" : "AI employees · pilot"}</legend>
      <div className="flex flex-wrap gap-2">
        {(["quality", "sales"] as const).map(key => (
          <button type="button" key={key} aria-pressed={key === role} onClick={() => choose(key)}
            className="rounded-lg border border-[var(--border)] px-3 py-2 aria-pressed:bg-emerald-400 aria-pressed:text-slate-950">
            {key === "quality" ? "AI Quality Manager" : "AI Sales"}
          </button>
        ))}
      </div>
      <label className="grid gap-2">
        {quality
          ? ru ? "Вставьте сводку проверки корзины (summary) или свои наблюдения. Модель анализирует данные без посещения сайта." : "Paste the cart check summary or your observations. The model reviews evidence without visiting the site."
          : ru ? "Опишите компанию и подходящие заказы с источниками. Получите оценку и черновик без рассылки." : "Provide a company profile and leads with sources. Get a shortlist and an unsent draft."}
        <textarea rows={4} value={input} onChange={e => update({ ...inputs, [role]: e.target.value })}
          className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3"
          placeholder={quality ? "Chromium viewport 360x800 failed checkout, 1366x768 passed" : ru ? "Монтаж без проекта. Лот A требует проектирования, лот B — только монтаж." : "Installation only. Lot A requires design, lot B installation only."} />
      </label>
      <p className="text-xs">{input.length}/350 · {ru ? "Только открытые данные. Проверьте два шага и цену перед передачей внешним моделям." : "Public data only. Review both steps and the price before sharing with external models."}</p>
      <button type="button" className="rounded-lg border border-emerald-500/50 px-3 py-2 disabled:opacity-50"
        disabled={!draft} onClick={() => {
          if (draft && apply(draft)) update({ ...inputs, [role]: "" });
        }}>
        {ru ? "Заполнить два шага без запуска" : "Prepare two steps without running"}
      </button>
    </fieldset>
  );
}
