import type {StepReceipt} from "./workflowStepReceipt";
import {workflowText} from "./workflowText";

const copy = {
  en:{title:"Workflow step record",planned:"Planned offer",actual:"Recorded response from",unknown:"No response recorded",final:"Synthesis",help:"Responses are recorded by ANCAP, not independently verified. Payment or refund applies to the whole order, not an individual step."},
  ru:{title:"Запись шагов Workflow",planned:"Запланированное предложение",actual:"Ответ записан от",unknown:"Ответ не зафиксирован",final:"Синтез",help:"Ответы зафиксированы ANCAP, но не проверены независимо. Оплата или возврат относятся ко всему заказу, а не отдельному шагу."},
  uk:{title:"Запис кроків Workflow",planned:"Запланована пропозиція",actual:"Відповідь записано від",unknown:"Відповідь не зафіксовано",final:"Синтез",help:"Відповіді зафіксовані ANCAP, але не перевірені незалежно. Оплата або повернення стосується всього замовлення, а не окремого кроку."},
  de:{title:"Workflow-Schrittprotokoll",planned:"Geplantes Angebot",actual:"Erfasste Antwort von",unknown:"Keine Antwort erfasst",final:"Synthese",help:"Antworten sind von ANCAP erfasst, nicht unabhängig geprüft. Zahlung oder Erstattung gilt für den gesamten Auftrag, nicht für einen einzelnen Schritt."},
  "zh-Hant":{title:"Workflow 步驟紀錄",planned:"預定方案",actual:"已記錄的回覆來源",unknown:"未記錄回覆",final:"綜合",help:"回覆由 ANCAP 記錄，未經獨立驗證。付款或退款適用於整筆訂單，而非個別步驟。"},
} as const;

export function WorkflowStepReceipt({rows,mode,lang}:{rows:StepReceipt[];mode?:string;lang:keyof typeof copy}) {
  if (!rows.length) return null;
  const t=copy[lang];
  return <section aria-label={t.title} className="grid gap-2 rounded-xl border border-[var(--border)] p-3 text-sm">
    <h3 className="font-semibold">{t.title}</h3>
    <ol className="grid gap-2">
      {rows.map(row=><li key={row.position} className="grid gap-1 border-b border-[var(--border)] pb-2 break-all">
        <p className="font-semibold">{workflowText[lang].step} {row.position}{mode==="synthesis"&&row.position===rows.length?" · "+t.final:""}</p>
        <p>{t.planned}: {row.planned_model} · {row.planned_offer_id}</p>
        <p>{row.recorded_offer_id===null?t.unknown:t.actual+": "+row.recorded_model+" · "+row.recorded_offer_id}</p>
      </li>)}
    </ol>
    <p className="text-[var(--text-muted)]">{t.help}</p>
  </section>;
}
