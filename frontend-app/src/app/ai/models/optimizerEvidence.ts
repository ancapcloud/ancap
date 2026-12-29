export type OptimizerOffer = { id: string; model: string; price_eur: string };
export type OptimizerEvidence = OptimizerOffer & { rating: number | null; latency_ms: number | null; paid: number; refunded: number };
export type OptimizerPlan = { offers: OptimizerEvidence[]; original_offers: OptimizerEvidence[]; initial_price_eur: string; price_eur: string; saving_acp: string; received_at: string; priority: string };

function object(value:unknown): value is Record<string,unknown> {
  return !!value && typeof value==="object" && !Array.isArray(value);
}

// Exact hundredths, not floating-point coercion of a potentially malformed
// snapshot. Accept compatible decimal serialization with trailing zeroes.
export function optimizerCents(value:unknown):number|null {
  if(typeof value!=="string" || value.length>64 || value.trim()!==value || !/^\d+(?:\.\d{1,2}0*)?$/.test(value))return null;
  const [whole,fraction=""]=value.split(".");
  const cents=Number(whole)*100+Number(fraction.slice(0,2).padEnd(2,"0"));
  return Number.isSafeInteger(cents)?cents:null;
}

function readEvidence(value:unknown):OptimizerEvidence {
  if(!object(value))throw Error("Invalid optimizer evidence");
  const {id,model,price_eur,latency_ms,rating,paid,refunded}=value;
  const cents=optimizerCents(price_eur);
  const count=(n:unknown):n is number=>typeof n==="number"&&Number.isSafeInteger(n)&&n>=0;
  if(typeof id!=="string"||!id.trim()||id.length>128||
     typeof model!=="string"||!model.trim()||model.length>2000||
     cents===null||cents<=0||typeof price_eur!=="string"||
     !(latency_ms===null||count(latency_ms))||!count(paid)||!count(refunded)||
     !Number.isSafeInteger(paid+refunded))throw Error("Invalid optimizer evidence");
  const total=paid+refunded;
  if(total===0 ? rating!==null : typeof rating!=="number"||!Number.isFinite(rating)||rating<0||rating>100||
      Math.abs(rating-(100*paid/total))>0.050001)throw Error("Invalid supplier history");
  return {id,model,price_eur,latency_ms,rating:rating as number|null,paid,refunded};
}

export function readOptimizerPlan(data:unknown, ids:readonly string[], priority:string, receivedAt:string):OptimizerPlan {
  if(!object(data)||ids.length<1||ids.length>5||!["price","latency","reliability","balanced"].includes(priority)||
     !Array.isArray(data.original_offers)||!Array.isArray(data.offers)||
     data.original_offers.length!==ids.length||data.offers.length!==ids.length)throw Error("Invalid optimizer response");
  const original_offers=data.original_offers.map(readEvidence), offers=data.offers.map(readEvidence);
  const before=optimizerCents(data.initial_price_eur),after=optimizerCents(data.price_eur),saving=optimizerCents(data.saving_acp);
  const sum=(rows:OptimizerEvidence[])=>rows.reduce((total,row)=>total+optimizerCents(row.price_eur)!,0);
  // A repeated listing must describe the same public and statistical snapshot.
  const seen=new Map<string,string>();
  for(const row of [...original_offers,...offers]){
    const signature=JSON.stringify([row.model,optimizerCents(row.price_eur),row.latency_ms,row.rating,row.paid,row.refunded]);
    if(seen.has(row.id)&&seen.get(row.id)!==signature)throw Error("Conflicting optimizer evidence");
    seen.set(row.id,signature);
  }
  if(original_offers.some((row,i)=>row.id!==ids[i]||row.model!==offers[i].model||
       optimizerCents(offers[i].price_eur)!>optimizerCents(row.price_eur)!)||
     before===null||after===null||saving===null||before!==sum(original_offers)||after!==sum(offers)||
     (before===after&&saving!==0)||(before>after&&saving===0)||
     typeof data.initial_price_eur!=="string"||typeof data.price_eur!=="string"||typeof data.saving_acp!=="string")
    throw Error("Inconsistent optimizer comparison");
  // ACP conversion is server-configured; do not infer it from EUR cents.
  return {original_offers,offers,initial_price_eur:data.initial_price_eur,price_eur:data.price_eur,saving_acp:data.saving_acp,priority,received_at:receivedAt};
}

export function sameOptimizerOffer(a:OptimizerOffer|undefined,b:OptimizerOffer):boolean {
  const cents=optimizerCents(a?.price_eur);
  return !!a&&a.id===b.id&&a.model===b.model&&cents!==null&&cents===optimizerCents(b.price_eur);
}
