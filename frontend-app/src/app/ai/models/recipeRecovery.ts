import type {SubmittedSubscription} from "./checkoutRecovery";

type StorageAccess = Pick<Storage,"getItem"|"setItem"|"removeItem">;
type Source = () => StorageAccess;
const browserStorage: Source = () => window.sessionStorage;
const prefix = "ancap-recipe-submitted-v1:";
export type RecipeSubmission = {kind:"order";quoteId:string} |
  {kind:"subscription";subscription:SubmittedSubscription};
type Recovery = {status:"empty"|"blocked"} | {status:"pending";submission:RecipeSubmission};
const id = (v:unknown): v is string => typeof v==="string" && v.length>=1 && v.length<=128 && !/[^A-Za-z0-9_-]/.test(v);
const amount = (v:unknown): v is string => typeof v==="string" && /^[0-9]{1,12}\.[0-9]{2}$/.test(v) && v.trim()===v && Number(v)>0;
function valid(value:unknown): value is RecipeSubmission {
  if(!value||typeof value!=="object")return false;
  const r=value as Record<string,unknown>;
  if(Object.keys(r).length!==2)return false;
  if(r.kind==="order")return id(r.quoteId);
  if(r.kind!=="subscription"||!r.subscription||typeof r.subscription!=="object")return false;
  const s=r.subscription as Record<string,unknown>;
  return Object.keys(s).length===5&&id(s.id)&&id(s.recipeId)&&
    (s.intervalHours===1||s.intervalHours===24||s.intervalHours===168)&&
    amount(s.perRun)&&amount(s.capAcp);
}
function stored(storage:StorageAccess,ownerId:string):Recovery {
  if(!id(ownerId))return {status:"blocked"};
  const raw=storage.getItem(prefix+ownerId);
  if(raw===null)return {status:"empty"};
  if(raw.length>1024)return {status:"blocked"};
  const submission:unknown=JSON.parse(raw);
  return valid(submission)?{status:"pending",submission}:{status:"blocked"};
}
function canonical(s:RecipeSubmission):string {
  if(s.kind==="order")return JSON.stringify({kind:s.kind,quoteId:s.quoteId});
  const {id,recipeId,intervalHours,perRun,capAcp}=s.subscription;
  return JSON.stringify({kind:s.kind,subscription:{id,recipeId,intervalHours,perRun,capAcp}});
}
// One shared guard for run-once and subscription creation, scoped to this
// buyer in this tab. Persist only identifiers and immutable subscription terms.
export function restoreRecipeSubmission(ownerId:string,source:Source=browserStorage):Recovery {
  try{return stored(source(),ownerId);}catch{return {status:"blocked"};}
}
export function persistRecipeSubmission(ownerId:string,submission:RecipeSubmission,source:Source=browserStorage):boolean {
  try{
    const storage=source();
    if(!valid(submission)||stored(storage,ownerId).status!=="empty")return false;
    storage.setItem(prefix+ownerId,canonical(submission));
    return true;
  }catch{return false;}
}
export function clearRecipeSubmission(ownerId:string,submission:RecipeSubmission,source:Source=browserStorage):boolean {
  try{
    const storage=source(),found=stored(storage,ownerId);
    if(!valid(submission)||found.status!=="pending"||canonical(found.submission)!==canonical(submission))return false;
    storage.removeItem(prefix+ownerId);
    return true;
  }catch{return false;}
}
