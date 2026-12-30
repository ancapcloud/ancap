import { orderId } from "./orderLink";

export type SharedOffer = {
  id:string; model:string; price_eur:string; checked_at:string; latency_ms:number;
  runtime:"hosted"|"local"; per_request:{charge_acp:string; racp_equivalent:string; fee_acp:string; provider_acp:string};
};

export function offerHref(value:unknown):string|null {
  const id=orderId(value);
  return id ? "/ai/models/offer/"+id : null;
}

const decimal=(v:unknown):v is string=>typeof v==="string" && /^\d{1,24}(?:\.\d{1,8})?$/.test(v);
const positive=(v:unknown):v is string=>decimal(v) && /[1-9]/.test(v);

export function readSharedOffer(value:unknown, expected:string):SharedOffer|null {
  if(!value || typeof value!=="object" || Array.isArray(value)) return null;
  const r=value as Record<string,unknown>, id=orderId(expected);
  if(!id || orderId(r.id)!==id || r.paid_available!==true || r.check_fresh!==true ||
    typeof r.model!=="string" || !r.model.trim() || r.model.length>100 || !positive(r.price_eur) ||
    typeof r.checked_at!=="string" || r.checked_at.length>64 || !Number.isFinite(Date.parse(r.checked_at)) ||
    typeof r.latency_ms!=="number" || !Number.isSafeInteger(r.latency_ms) || r.latency_ms<0 ||
    (r.runtime!=="hosted" && r.runtime!=="local") ||
    !r.per_request || typeof r.per_request!=="object" || Array.isArray(r.per_request)) return null;
  const c=r.per_request as Record<string,unknown>;
  if(!positive(c.charge_acp) || !positive(c.racp_equivalent) || !decimal(c.fee_acp) || !decimal(c.provider_acp)) return null;
  return {id,model:r.model,price_eur:r.price_eur,checked_at:r.checked_at,latency_ms:r.latency_ms,runtime:r.runtime,
    per_request:{charge_acp:c.charge_acp,racp_equivalent:c.racp_equivalent,fee_acp:c.fee_acp,provider_acp:c.provider_acp}};
}

export function sameSharedOffer(publicOffer:SharedOffer,buyerOffer:SharedOffer|null):boolean {
  return !!buyerOffer && publicOffer.id===buyerOffer.id && publicOffer.model===buyerOffer.model &&
    publicOffer.price_eur===buyerOffer.price_eur && publicOffer.runtime===buyerOffer.runtime &&
    publicOffer.checked_at===buyerOffer.checked_at &&
    publicOffer.per_request.charge_acp===buyerOffer.per_request.charge_acp &&
    publicOffer.per_request.racp_equivalent===buyerOffer.per_request.racp_equivalent &&
    publicOffer.per_request.fee_acp===buyerOffer.per_request.fee_acp &&
    publicOffer.per_request.provider_acp===buyerOffer.per_request.provider_acp;
}
