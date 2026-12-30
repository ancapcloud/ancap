"use client";

import { useState } from "react";
import { WorkflowResultAssessment } from "@/components/WorkflowResultAssessment";
import { assessableReport } from "./reportAssessment";

export function ReportAssessment({ run, ownerId, ru }: {run: unknown; ownerId: string; ru: boolean}) {
  const target = assessableReport(run, ownerId);
  if (!target) return null;
  return <div className="print:hidden"><AssessmentEntry key={ownerId + ":" + target.id + ":" + target.hash} {...target} ru={ru}/></div>;
}

function AssessmentEntry({id, hash, ru}: {id: string; hash: string; ru: boolean}) {
  const [open, setOpen] = useState(false);
  return open
    ? <WorkflowResultAssessment runId={id} resultHash={hash} initialCurrency="EUR"/>
    : <section className="grid gap-2 rounded-xl border border-[var(--border)] p-4">
        <p>{ru ? "Проверьте отчёт и при желании сохраните приватное решение и затраченное время. Оценка не запускает оплату или модель." : "Review the report and optionally save your private decision and effort. Assessment does not start payment or a model."}</p>
        <button type="button" className="w-fit rounded-xl border border-[var(--border)] px-4 py-3" onClick={()=>setOpen(true)}>{ru ? "Открыть оценку отчёта" : "Open report assessment"}</button>
      </section>;
}
