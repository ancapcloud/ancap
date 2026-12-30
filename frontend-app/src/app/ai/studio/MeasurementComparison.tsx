"use client";
import type { Language } from "@/locales/translations";
import {compareObservations,type Observation,type Currency} from "./observedMeasurements";

const copy={
  en:{title:"Optional observed run measurements",note:"Enter your own elapsed time and total actual cost for each sample from runs on the same input. These values are not measured by ANCAP, not current prices or verified performance. They stay in this editor only. Use a decimal point or comma, no thousands separators.",before:"Original",after:"Revised",seconds:"Elapsed time (seconds)",cost:"Actual cost",currency:"Currency",timeDelta:"Time change (after − before)",costDelta:"Cost change (after − before)",invalidTime:"Enter a positive time, up to 3 decimal places and 9 whole digits.",invalidCost:"Enter a nonnegative cost, up to 8 decimal places and 9 whole digits.",mixed:"Different currencies: no cost comparison or conversion.",missing:"Two valid measurements required"},
  ru:{title:"Необязательные измерения запусков",note:"Укажите собственные измерения времени и полной фактической стоимости каждого примера при запуске с одинаковыми входными данными. Это не измерения ANCAP, не текущие цены и не подтверждённая производительность. Данные остаются в редакторе. Десятичный разделитель — точка или запятая, без разделителей тысяч.",before:"Исходный",after:"Изменённый",seconds:"Время (секунды)",cost:"Фактическая стоимость",currency:"Валюта",timeDelta:"Изменение времени (после − до)",costDelta:"Изменение стоимости (после − до)",invalidTime:"Укажите положительное время: до 3 знаков после запятой и 9 до неё.",invalidCost:"Укажите неотрицательную стоимость: до 8 знаков после запятой и 9 до неё.",mixed:"Разные валюты: без сравнения стоимости или конвертации.",missing:"Нужны два корректных измерения"},
  uk:{title:"Необов’язкові вимірювання запусків",note:"Вкажіть власні вимірювання часу та повної фактичної вартості кожного зразка для запусків на однакових вхідних даних. Це не вимірювання ANCAP, не поточні ціни й не підтверджена продуктивність. Дані залишаються в редакторі. Десятковий роздільник — крапка або кома, без роздільників тисяч.",before:"Початковий",after:"Змінений",seconds:"Час (секунди)",cost:"Фактична вартість",currency:"Валюта",timeDelta:"Зміна часу (після − до)",costDelta:"Зміна вартості (після − до)",invalidTime:"Вкажіть додатний час: до 3 знаків після коми й 9 до неї.",invalidCost:"Вкажіть невід’ємну вартість: до 8 знаків після коми й 9 до неї.",mixed:"Різні валюти: без порівняння вартості або конвертації.",missing:"Потрібні два коректні вимірювання"},
  de:{title:"Optionale beobachtete Laufmesswerte",note:"Geben Sie selbst gemessene Laufzeiten und tatsächliche Gesamtkosten für beide Beispiele bei gleicher Eingabe an. Keine ANCAP-Messwerte, aktuellen Preise oder verifizierte Leistung. Die Werte bleiben im Editor. Dezimalpunkt oder -komma, keine Tausendertrennzeichen.",before:"Original",after:"Überarbeitet",seconds:"Laufzeit (Sekunden)",cost:"Tatsächliche Kosten",currency:"Währung",timeDelta:"Zeitänderung (nachher − vorher)",costDelta:"Kostenänderung (nachher − vorher)",invalidTime:"Positive Zeit mit bis zu 3 Nachkommastellen und 9 Vorkommastellen eingeben.",invalidCost:"Nichtnegative Kosten mit bis zu 8 Nachkommastellen und 9 Vorkommastellen eingeben.",mixed:"Unterschiedliche Währungen: kein Kostenvergleich und keine Umrechnung.",missing:"Zwei gültige Messwerte erforderlich"},
  "zh-Hant":{title:"選填的實際執行測量值",note:"請輸入以相同輸入執行兩個範例時自行測得的時間與實際總成本。這不是 ANCAP 測量值、目前價格或已驗證效能。數值僅保留在編輯器。使用小數點或逗號，不使用千分位符號。",before:"原始",after:"修改後",seconds:"耗時（秒）",cost:"實際成本",currency:"貨幣",timeDelta:"時間變化（修改後 − 修改前）",costDelta:"成本變化（修改後 − 修改前）",invalidTime:"請輸入正數時間，最多 3 位小數、9 位整數。",invalidCost:"請輸入非負成本，最多 8 位小數、9 位整數。",mixed:"貨幣不同：不比較成本或換算。",missing:"需要兩個有效測量值"},
} satisfies Record<Language,Record<string,string>>;

export function MeasurementComparison({lang,before,after,onBefore,onAfter}:{lang:Language;before:Observation;after:Observation;onBefore:(value:Observation)=>void;onAfter:(value:Observation)=>void}) {
  const c=copy[lang];
  const result=compareObservations(before,after);
  const input="mt-1 block w-full min-w-0 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-2 text-sm";
  return <section aria-labelledby="studio-observed-title" className="space-y-2 rounded-lg border border-[var(--border)] p-3">
    <h5 id="studio-observed-title" className="text-sm font-medium">{c.title}</h5>
    <p className="text-xs leading-6 text-[var(--text-muted)]">{c.note}</p>
    <div className="grid gap-3 sm:grid-cols-2">
      {([{key:"before",label:c.before,value:before,update:onBefore,time:result.timeBefore,cost:result.costBefore},{key:"after",label:c.after,value:after,update:onAfter,time:result.timeAfter,cost:result.costAfter}]).map(({key,label,value,update,time,cost})=><fieldset key={key} className="min-w-0 space-y-2">
        <legend className="text-xs font-medium">{label}</legend>
        <label className="block text-xs">{label}: {c.seconds}
          <input className={input} inputMode="decimal" autoComplete="off" value={value.seconds} aria-invalid={time.status==="invalid"} onChange={e=>update({...value,seconds:e.target.value})}/>
        </label>
        {time.status==="invalid"&&<p className="text-xs">{c.invalidTime}</p>}
        <label className="block text-xs">{label}: {c.currency}
          <select className={input} aria-label={label+": "+c.currency} value={value.currency} onChange={e=>update({...value,currency:e.target.value as Currency,cost:""})}><option>EUR</option><option>ACP</option></select>
        </label>
        <label className="block text-xs">{label}: {c.cost}
          <input className={input} inputMode="decimal" autoComplete="off" value={value.cost} aria-invalid={cost.status==="invalid"} onChange={e=>update({...value,cost:e.target.value})}/>
        </label>
        {cost.status==="invalid"&&<p className="text-xs">{c.invalidCost}</p>}
      </fieldset>)}
    </div>
    <div role="status" className="space-y-1 text-xs">
      <p>{c.timeDelta}: {result.timeDelta===null?c.missing:result.timeDelta+" s"}</p>
      <p>{c.costDelta}: {result.mixed?c.mixed:result.costDelta===null?c.missing:result.costDelta+" "+before.currency}</p>
    </div>
  </section>;
}
