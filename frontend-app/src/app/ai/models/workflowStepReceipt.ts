// Never derive an actual response from the quote, attempted calls, or order status.
export type StepReceipt = {
  position:number;
  planned_offer_id:string;
  planned_model:string;
  recorded_offer_id:string|null;
  recorded_model:string|null;
};
const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;
const id = (v:unknown):v is string => typeof v === "string" && uuid.test(v);
const model = (v:unknown):v is string => typeof v === "string" && v.length > 0 && v.length <= 100;
export function readStepReceipts(value:unknown):StepReceipt[] {
  if (!Array.isArray(value) || value.length < 2 || value.length > 5) return [];
  const result:StepReceipt[] = [];
  for (let i=0;i<value.length;i++) {
    const row=value[i];
    if (!row || typeof row !== "object" || Array.isArray(row) || row.position !== i+1
        || !id(row.planned_offer_id) || !model(row.planned_model)
        || !(row.recorded_offer_id === null && row.recorded_model === null
            || id(row.recorded_offer_id) && model(row.recorded_model))) return [];
    result.push({position:i+1,planned_offer_id:row.planned_offer_id,planned_model:row.planned_model,
      recorded_offer_id:row.recorded_offer_id,recorded_model:row.recorded_model});
  }
  return result;
}
