import { optimizerCents } from "./optimizerEvidence";

/** Read only freshly inspected public terms; never use historical comparison prices. */
export function readTeamSelection(ids: readonly string[], input: unknown): {id:string;model:string;price_eur:string}[] {
  if (ids.length < 2 || ids.length > 5 || new Set(ids).size !== ids.length ||
      !Array.isArray(input) || input.length !== ids.length) throw Error("Incomplete team");
  return ids.map((id,i)=>{
    const row=input[i];
    if(!row || typeof row!=="object" || row.id!==id ||
       row.paid_available!==true || row.check_fresh!==true ||
       typeof row.model!=="string" || !row.model.trim() ||
       typeof row.price_eur!=="string" || !(Number(optimizerCents(row.price_eur))>0))
      throw Error("Unavailable team offer");
    return {id,model:row.model,price_eur:row.price_eur};
  });
}
