// A failed GET (including 404) or an unrelated/malformed result is not proof
// that the prior paid submission failed. Only a matching order releases the
// current form's recovery lock.
export function matchesSubmittedOrder(order:unknown, quoteId:string):boolean {
  if(!order||typeof order!=="object")return false;
  const row=order as {quote_id?:unknown;status?:unknown};
  return row.quote_id===quoteId && typeof row.status==="string" &&
    ["reserved","review","disputed","paid","refunded"].includes(row.status);
}

// The server uses the subscription request_id as the saved subscription ID.
// Remaining runs and status can change before recovery; immutable terms cannot.
export type SubmittedSubscription={
  id:string;recipeId:string;intervalHours:number;perRun:string;capAcp:string;
};

function matchesAmount(value:unknown,expected:string){
  return (typeof value==="number"||typeof value==="string"&&value.trim()!=="")&&
    Number.isFinite(Number(value))&&Number(value)===Number(expected);
}

export function matchesSubmittedSubscription(value:unknown,expected:SubmittedSubscription):boolean{
  if(!value||typeof value!=="object")return false;
  const row=value as {id?:unknown;recipe_id?:unknown;interval_hours?:unknown;per_run?:unknown;cap_acp?:unknown;status?:unknown};
  return row.id===expected.id&&row.recipe_id===expected.recipeId&&row.interval_hours===expected.intervalHours&&
    matchesAmount(row.per_run,expected.perRun)&&matchesAmount(row.cap_acp,expected.capAcp)&&
    typeof row.status==="string"&&["active","paused","cancelled","completed"].includes(row.status);
}

export function findSubmittedSubscription(rows:unknown,expected:SubmittedSubscription):boolean{
  if(!Array.isArray(rows))return false;
  const matching=rows.filter(row=>row&&typeof row==="object"&&row.id===expected.id);
  return matching.length===1&&matchesSubmittedSubscription(matching[0],expected);
}
