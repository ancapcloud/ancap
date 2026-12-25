// A failed GET (including 404) or an unrelated/malformed result is not proof
// that the prior paid submission failed. Only a matching order releases the
// current form's recovery lock.
export function matchesSubmittedOrder(order:unknown, quoteId:string):boolean {
  if(!order||typeof order!=="object")return false;
  const row=order as {quote_id?:unknown;status?:unknown};
  return row.quote_id===quoteId && typeof row.status==="string" &&
    ["reserved","review","disputed","paid","refunded"].includes(row.status);
}
