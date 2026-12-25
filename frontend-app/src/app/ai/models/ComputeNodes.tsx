"use client";
import {models} from "./ComputeTools";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { aiMarket } from "@/locales/aiMarket";
import { ComputeOrders, computeLabels } from "./ComputeOrders";
import {Operation,Reliability,TrialPanel,useTools,kinds,type Rating} from "./ComputeTools";
import { ConnectComputer } from "./ConnectComputer";
import { NodeConsent } from "./NodeConsent";
import { NodeModelClassConsent } from "./NodeModelClassConsent";
import { NodeControls, NodeSafetyNote } from "./NodeOwnerControls";

const labels = {
  en: ["My compute nodes","Node name","Register","Revoke access","Online","Offline","Revoked","Copy the secret now. It is shown only once.","Hide","Queue public sample","Verified","Estimated reward","Pilot only. No payouts. Nodes report their own metrics.","Queued","No signal"],
  ru: ["Мои вычислительные узлы","Название узла","Зарегистрировать","Отозвать доступ","В сети","Нет связи","Отключён","Сохраните секрет сейчас. Он показывается один раз.","Скрыть","Поставить тест в очередь","Проверено","Расчётное вознаграждение","Пилот без выплат. Показатели передаёт сам узел.","В очереди","Данных нет"],
  uk: ["Мої обчислювальні вузли","Назва вузла","Зареєструвати","Відкликати доступ","У мережі","Немає зв’язку","Вимкнено","Збережіть секрет зараз. Він показується лише раз.","Приховати","Додати тест до черги","Перевірено","Орієнтовна винагорода","Пілот без виплат. Дані передає вузол.","У черзі","Немає даних"],
  de: ["Meine Rechenknoten","Name","Registrieren","Zugriff widerrufen","Online","Offline","Deaktiviert","Schlüssel jetzt sichern. Er wird nur einmal angezeigt.","Ausblenden","Test einreihen","Geprüft","Geschätzte Vergütung","Pilot ohne Auszahlung. Messwerte vom Knoten gemeldet.","Eingereiht","Keine Daten"],
  "zh-Hant": ["我的運算節點","節點名稱","註冊","撤銷存取權","在線","離線","已撤銷","請立即儲存密鑰，僅顯示一次。","隱藏","加入公開測試","已驗證","預估報酬","試行期間不付款。指標由節點自行回報。","已排隊","沒有資料"],
};
type NodeRow = Rating & {
  daily_limit?:number|null;remaining_today?:number|null;
  floor_eur?:string;current_eur?:string;operation?:string;model?:string|null;
  loads?:{id:string;source:string;model:string;status:string;detail?:string|null;checks_passed?:boolean;owner_consented?:boolean;model_class?:string|null}[];
  trading_enabled?: boolean; latency_ms?:number; valid_until?:string; price_eur?:string; earned_acp?:string;
  id:string; name:string; enabled:boolean; paused?:boolean; dropped?:boolean; online:boolean; seen_at:string|null;
  ceiling_cpu_percent?:number; ceiling_ram_spare_mb?:number; ceiling_jobs_per_day?:number|null;
  ceiling_jobs_remaining?:number|null; ceiling_hour_start?:number|null; ceiling_hour_end?:number|null;
  metrics:null|{coder?:boolean;qwen?:boolean;catalog_v2?:boolean;models?:{id:string;source:string;name:string}[];cpu_percent:number;cpu_count:number;gpu_percent:number|null;gpu_count:number|null;ram_total_mb:number;ram_used_mb:number};
  verified_jobs:number; estimated_acp:string;
};
const button="rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold disabled:opacity-50";

export function ComputeNodes() {
  const {lang}=useLanguage();
  const t=labels[lang], c=aiMarket[lang];
  const trading=computeLabels[lang];
  const tools=useTools();
  const [network,setNetwork]=useState<Network|null>(null);
  const [rows,setRows]=useState<NodeRow[]>([]);
  const opened=true;
  const [version,refresh]=useState(0);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState(false);
  const [secret,setSecret]=useState<{id:string;token:string}|null>(null);
  const [consent,setConsent]=useState(false);
  const [job,setJob]=useState<{id:string;status:string;attempts:number}|null>(null);
  const pending=job?.status==="queued" || job?.status==="running";
  useEffect(()=>{
    if (!opened || !pending || !job) return;
    const controller=new AbortController();
    const timer=window.setInterval(async ()=>{
      try {
        const next=await apiFetch("/compute/jobs/"+job.id,{cache:"no-store",signal:controller.signal});
        if (!controller.signal.aborted && next?.id===job.id) {
          setJob(next);
          if (next.status==="verified") refresh(n=>n+1);
        }
      } catch { if(!controller.signal.aborted) setError(true); }
    },5000);
    return ()=>{ controller.abort();window.clearInterval(timer); };
  },[opened,pending,job]);
  useEffect(()=>{
    if (!opened) return;
    const controller=new AbortController();
    async function load(){
      try {
        const list=await apiFetch("/compute/nodes",{cache:"no-store",signal:controller.signal});
        if (!controller.signal.aborted && Array.isArray(list)) setRows(list);
      } catch { if (!controller.signal.aborted) setError(true); }
    }
    async function update(){
      void load();
      try{
        const data=await apiFetch("/compute/network",{cache:"no-store",signal:controller.signal});
        if(!controller.signal.aborted)setNetwork(typeof data?.online==="number"?data:null);
      }catch{if(!controller.signal.aborted)setNetwork(null)}
    }
    void update();
    const timer=window.setInterval(update,20000);
    return ()=>{ controller.abort(); window.clearInterval(timer); };
  },[opened,version]);
  async function send(path:string,body?:object){
    if (busy) return;
    setBusy(true);setError(false);
    try {
      const result=await apiFetch("/compute/"+path,body?{method:"POST",body:JSON.stringify(body)}:{method:"DELETE"});
      if(path==="nodes") setSecret(result);
      if(path==="jobs") setJob(result);
      if(path==="nodes/"+secret?.id) setSecret(null);
      refresh(n=>n+1);
    } catch {setError(true);}
    finally {setBusy(false);}
  }
  return <section id="compute" className="mt-8 scroll-mt-24 rounded-2xl border-2 border-emerald-500/40 bg-[var(--card)] p-5 sm:p-7">
    <h2 className="text-2xl font-semibold tracking-tight">{t[0]}</h2>
    <p className="mt-2 text-sm text-[var(--text-muted)]">{lang==="ru"?"Подключите компьютер, запустите агент и продавайте CPU, GPU или локальную модель. Это основной способ предложить мощности на этой странице.":lang==="de"?"Computer verbinden, Agent starten und CPU, GPU oder ein lokales Modell anbieten. Das ist der Hauptweg, Kapazität auf dieser Seite anzubieten.":lang==="uk"?"Підключіть комп’ютер, запустіть агент і продавайте CPU, GPU або локальну модель. Це основний спосіб запропонувати потужності на цій сторінці.":lang==="zh-Hant"?"連接電腦、啟動代理程式，並出售 CPU、GPU 或本機模型。這是本頁提供算力的主要方式。":"Connect a computer, start the agent, and sell CPU, GPU or a local model. This is the primary way to offer capacity on this page."}</p>
    <p className="my-3 text-sm text-[var(--text-muted)]">{trading[9]}</p>
    <ConnectComputer/>
    <p className="my-3 text-sm"><Link href="/connect-earn" className="underline">{lang==="ru"?"Подключить и заработать":lang==="de"?"Verbinden und verdienen":lang==="uk"?"Підключити і заробити":lang==="zh-Hant"?"連接並賺取":"Connect and earn"}</Link></p>
    <NodeSafetyNote/>
    {opened&&network&&<NetworkPanel data={network} ru={lang==="ru"}/>}
    {opened && <><ComputeOrders/><TrialPanel/></>}
    <NodeConsent onAccepted={setConsent}/>
    <form className="flex flex-wrap gap-2" onSubmit={e=>{
      e.preventDefault();
      const name=String(new FormData(e.currentTarget).get("name")).trim();
      if(name && consent) void send("nodes",{name});
    }}>
      <input className="min-w-0 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2" name="name" required maxLength={64} aria-label={t[1]} placeholder={t[1]}/>
      <button className={button} disabled={busy || !!secret || !consent}>{t[2]}</button>
      <button className={button} type="button" disabled={busy || pending} onClick={()=>void send("jobs",{request_id:crypto.randomUUID()})}>{t[9]}</button>
      <button className={button} type="button" onClick={()=>{setError(false);refresh(n=>n+1);}}>{c.refresh}</button>
    </form>
    {secret && <div className="my-4 grid gap-2 rounded-xl bg-[var(--card)] p-4">
      <p>{lang==="ru"?"Узел зарегистрирован. Токен остаётся только на этом компьютере и здесь не показывается. Используйте одну команду на /computer-help.":lang==="de"?"Knoten registriert. Das Token bleibt nur auf diesem Computer und wird hier nicht gezeigt. Nutzen Sie den einen Befehl auf /computer-help.":lang==="uk"?"Вузол зареєстровано. Токен лишається лише на цьому комп’ютері і тут не показується. Скористайтеся однією командою на /computer-help.":lang==="zh-Hant"?"節點已註冊。權杖只留在這台電腦上，此處不顯示。請使用 /computer-help 的一條指令。":"Node registered. The token stays only on this computer and is not shown here. Use the one command on /computer-help."}</p>
      <Link href="/computer-help" className="underline">{lang==="ru"?"Помощь с компьютером":lang==="de"?"Computerhilfe":lang==="uk"?"Допомога з комп’ютером":lang==="zh-Hant"?"電腦協助":"Computer help"}</Link>
      <button className={button} onClick={()=>setSecret(null)}>{t[8]}</button>
    </div>}
    {error && <p role="alert">{c.error}</p>}
    {job && <p role="status" className="mt-2 break-all text-sm">{job.status==="verified"?t[10]:job.status==="queued"?t[13]:job.status==="running"?aiMarket[lang].loading:c.error} · {job.id} · {job.attempts}/3</p>}
    <div className="mt-4 grid gap-3 md:grid-cols-2">
      {rows.map(n=><div key={n.id} className="min-w-0 rounded-xl bg-[var(--bg)] p-4">
        <h3 className="break-words font-semibold">{n.name} · {!n.enabled?t[6]:n.paused?(lang==="ru"?"Пауза":"Paused"):n.dropped?(lang==="ru"?"Выпал":"Dropped"):n.online?t[4]:t[5]}</h3>
        {(n.paused || n.dropped) ? <p role="status" className="text-xs text-[var(--text-muted)]">{lang==="ru"?"Система продолжает работу на оставшихся узлах.":"The system continues on the remaining nodes."}</p> : null}
        <NodeControls node={n} onChanged={()=>refresh(v=>v+1)}/>
        {n.enabled && <NodeModelClassConsent nodeId={n.id} onChanged={()=>refresh(v=>v+1)}/>}
        <p className="text-xs text-[var(--text-muted)]">{n.seen_at?new Date(n.seen_at).toLocaleString(lang):t[14]}</p>
        {n.metrics && <div className="my-3 grid gap-1 text-sm tabular-nums">
          <span>CPU × {n.metrics.cpu_count} · {n.metrics.cpu_percent}%</span>
          <span>GPU · {n.metrics.gpu_percent==null?t[14]:n.metrics.gpu_percent.toFixed(1)+"%"}</span>
          <span>RAM · {n.metrics.ram_used_mb} / {n.metrics.ram_total_mb} MiB</span>
        </div>}
        <p>{t[10]} · {n.verified_jobs}</p>
        <p>{trading[7]} · {n.earned_acp ?? "0.00"} ACP</p>
        <p className="mb-3 text-sm text-[var(--text-muted)]">{t[11]} · {n.estimated_acp} ACP</p>
        {n.latency_ms && n.valid_until && <p className="text-sm">{trading[8]} · {n.latency_ms} ms · {new Date(n.valid_until).toLocaleString(lang)}</p>}
        <Reliability node={n}/>
        {n.floor_eur&&<p>{lang==="ru"?"Сейчас":"Current"} €{n.current_eur} · €{n.floor_eur} – €{n.price_eur}</p>}
        {n.price_eur && <p>{n.operation==="local"?(n.model||models.local):models[n.operation||""]||tools[kinds.indexOf(n.operation || "count")]}</p>}
        {!!n.metrics?.models?.length && <p className="break-words text-sm">{lang==="ru"?"Локальные модели":"Local models"} · {n.metrics.models.map(row=>row.name||row.id).join(", ")}</p>}
        {!!n.loads?.length && <p className="break-words text-sm">{n.loads.map(row=>row.model+" · "+row.status+(row.detail?" · "+row.detail:"")).join("; ")}</p>}
        {n.enabled && <form className="my-3 flex flex-wrap items-end gap-2" onSubmit={e=>{
          e.preventDefault();
          const form=new FormData(e.currentTarget);
          const source=String(form.get("source"));
          const model=String(form.get("model")||"").trim();
          const license=String(form.get("license")||"").trim();
          if(model){ e.currentTarget.reset(); void send("nodes/"+n.id+"/models",{source,model,...(license?{license}:{})}); }
        }}>
          <label>{lang==="ru"?"Источник":"Source"} <select name="source" className="rounded-lg border bg-[var(--bg)] p-2">
            <option value="huggingface">Hugging Face</option>
            <option value="ollama">Ollama</option>
            <option value="openai">{lang==="ru"?"LM Studio / llama.cpp / vLLM":"LM Studio / llama.cpp / vLLM"}</option>
          </select></label>
          <label>{lang==="ru"?"Модель":"Model"} <input className="min-w-0 rounded-xl border bg-[var(--bg)] p-2" name="model" required maxLength={128} placeholder="org/name or qwen2.5:3b"/></label>
          <label>{lang==="ru"?"Лицензия":"License"} <input className="min-w-0 rounded-xl border bg-[var(--bg)] p-2" name="license" maxLength={64} placeholder="Apache-2.0"/></label>
          <button className={button} disabled={busy}>{lang==="ru"?"Проверить модель":"Check model"}</button>
        </form>}
        {n.daily_limit && <p>{lang==="ru"?"Ежедневно · осталось заданий":"Daily · jobs remaining"} {n.remaining_today} / {n.daily_limit} · UTC</p>}
        {n.enabled && n.daily_limit ? <button type="button" className={button} disabled={busy} onClick={()=>void send("nodes/"+n.id+"/offer",{price_eur:null})}>{lang==="ru"?"Остановить продажи и продление":"Stop sales and renewal"}</button> : n.enabled && n.price_eur ? <button className={button} disabled={busy} onClick={()=>void send("nodes/"+n.id+"/offer",{price_eur:null})}>{trading[6]} · €{n.price_eur}</button> :
          n.trading_enabled && n.online && n.valid_until && Date.parse(n.valid_until)>Date.now() &&
          <form className="my-3 flex flex-wrap items-end gap-2" onSubmit={e=>{
            e.preventDefault();
            const price=String(new FormData(e.currentTarget).get("price"));
            const floor=String(new FormData(e.currentTarget).get("floor")||"");
            if(floor&&Number(floor)>Number(price)){setError(true);return;}
            const operation=String(new FormData(e.currentTarget).get("operation"));
            const model=String(new FormData(e.currentTarget).get("model")||"");
            const daily_limit=Number(new FormData(e.currentTarget).get("daily"));
            if(operation==="local"&&!model){setError(true);return;}
            if(daily_limit && (operation!=="stats"||floor)){window.alert(lang==="ru"?"Для автопродления выберите статистику и фиксированную цену.":"Auto-renew requires statistics and a fixed price.");return;}
            if(daily_limit&&!window.confirm((lang==="ru"?"Ежедневно до отзыва, 00:00 UTC. Заданий в сутки: ":"Daily until revoked, 00:00 UTC. Jobs per day: ")+daily_limit))return;
            const localOffer=operation==="local"||!!models[operation];
            const allow_bundle=(operation==="stats"||localOffer) && new FormData(e.currentTarget).has("bundle");
            if(window.confirm((allow_bundle?(lang==="ru"?"Workflow · приёмка или спор в течение 48 ч":"Workflow · 48h review or dispute"):localOffer?(lang==="ru"?"Локальная модель · выплата после приёмки, возврат через 48 ч":"Local model · paid on acceptance, refund after 48h"):tools[kinds.indexOf(operation)])+" · €"+(floor?floor+" – €":"")+price+" · "+trading[10])) void send("nodes/"+n.id+"/offer",{price_eur:price,operation,...(operation==="local"?{model}:{}),...(daily_limit?{daily_limit}:{}),...(floor?{floor_eur:floor}:{}),...(allow_bundle?{allow_bundle:true}:{})});
          }}>
            <Operation coder={!!n.metrics?.coder} qwen={!!n.metrics?.qwen} local={!!n.metrics?.models?.length} extended={!!n.metrics?.catalog_v2}/>
            {!!n.metrics?.models?.length && <label>{lang==="ru"?"Локальная модель":"Local model"} <select name="model" className="rounded-lg border bg-[var(--bg)] p-2">
              <option value="">{lang==="ru"?"Выберите модель":"Choose a model"}</option>
              {n.metrics.models.map(row=><option key={row.id} value={row.id}>{row.name||row.id}</option>)}
            </select></label>}
            {n.metrics?.catalog_v2&&<label><input type="checkbox" name="bundle"/> {lang==="ru"?"Разрешить Workflow с приёмкой и спорами. Автовыплата через 48 ч без спора.":"Allow Workflow review and disputes. Auto-payment after 48h without dispute."}</label>}
            <label>{lang==="ru"?"Минимум EUR по нагрузке (необязательно)":"Load-based floor EUR (optional)"} <input className="w-24 rounded border bg-transparent p-2" name="floor" type="number" step="0.01" min="0.01" max="10"/></label>
            <label>{trading[10]} <input className="max-w-full rounded-xl border bg-[var(--bg)] p-2" name="price" type="number" step="0.01" min="0.01" max="10" required/></label>
            <label>{lang==="ru"?"Автопродление статистики · заданий в сутки (необязательно)":"Auto-renew statistics · jobs per day (optional)"} <input className="w-24 rounded border bg-transparent p-2" name="daily" type="number" step="1" min="1" max="50"/></label>
            <button disabled={busy} className={button}>{trading[5]}</button>
          </form>}
        {n.enabled && <button className={button} disabled={busy} onClick={()=>{if(window.confirm(t[3]+" · "+n.name+"?"))void send("nodes/"+n.id);}}>{t[3]}</button>}
      </div>)}
    </div>
  </section>;
}

type Network={
  online:number;idle:number;cpu_threads:number;gpus:number;free_ram_mb:number;
  queued:number;running:number;offers:Record<string,number>;min_eur:Record<string,string>;
  my_paid:number;my_repeats:number;my_repeat_acp:string;my_repeat_workflows:number;my_unclassified:number;
};
function NetworkPanel({data:d,ru}:{data:Network;ru:boolean}){
  const tools=useTools();
  return <section className="mb-4 grid gap-3 rounded-xl border border-[var(--border)] p-4 text-sm tabular-nums">
    <h3 className="font-semibold">{ru?"Вычислительная сеть":"Compute network"}</h3>
    <div className="grid gap-3 sm:grid-cols-2">
      <div>
        <p>{ru?"Свободно / онлайн":"Idle / online"} · {d.idle} / {d.online}</p>
        <p>CPU × {d.cpu_threads} · GPU × {d.gpus} · RAM {Math.floor(d.free_ram_mb/1024*10)/10} GiB</p>
        <p>{ru?"Очередь":"Queued"} {d.queued} · {ru?"В работе":"Running"} {d.running}</p>
      </div>
      <div>
        <p>{ru?"Мои оплаченные запуски":"My paid runs"} · {d.my_paid}</p>
        <p>{ru?"Повторные запуски":"Repeat runs"} · {d.my_repeats} · {d.my_repeat_acp} ACP</p>
        <p>{ru?"Workflow с повторами":"Workflows with repeats"} · {d.my_repeat_workflows}</p>
        {!!d.my_unclassified&&<p>{ru?"Без идентификатора":"Unclassified"} · {d.my_unclassified}</p>}
      </div>
    </div>
    <div className="flex flex-wrap gap-2">
      {Object.entries(d.offers).map(([op,n])=><span className="rounded-lg bg-[var(--bg)] px-3 py-1" key={op}>{models[op]||tools[kinds.indexOf(op)]||op} × {n} · {ru?"от":"from"} €{d.min_eur[op]}</span>)}
    </div>
  </section>;
}
