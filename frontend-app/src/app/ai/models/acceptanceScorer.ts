import suite from "./acceptanceCases.json";
import { hasDuplicateKeys } from "./claimComparison";

export const audiences = ["shop", "creator", "developer", "web3"] as const;
export type Audience = typeof audiences[number];
export type CaseId = `${Audience}-${"before" | "after"}`;
export const cases = suite.cases;
export const suiteId = suite.suite;
export const maxAnswerBytes = 32768;
type Expected = Record<string, {value: string | number; sources: string[]}>;
export type Score = {passed:boolean; matched:number; total:number; issues:{code:string; key?:string}[]};
const exact = (x:unknown,keys:string[]):x is Record<string,unknown> => !!x && typeof x === "object" && !Array.isArray(x) && Object.keys(x).length === keys.length && keys.every(k=>Object.hasOwn(x,k));

// JavaScript JSON.parse loses the distinction between an integer and a float
// such as 20.0 or 2e1. All numeric claims in this fixed suite require literal
// JSON integers. Scan number tokens outside JSON strings, after strict parsing.
function integerTokens(raw:string):boolean {
  const tokens=raw.match(/"(?:\\[\s\S]|[^"\\])*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/g) || [];
  return tokens.every(token=>token.startsWith('"') || /^-?(?:0|[1-9]\d*)$/.test(token));
}

export function scoreAnswer(id:CaseId,raw:string):Score {
  const expected:Expected=cases[id].expected;
  const total=Object.keys(expected).length, issues:Score["issues"]=[];
  let matched=0;
  const finish=():Score=>({passed:issues.length===0&&matched===total,matched,total,issues});
  const reject=(code:string):Score=>{issues.push({code});return finish();};
  if(raw.length>maxAnswerBytes || new TextEncoder().encode(raw).length>maxAnswerBytes)return reject("answer_too_large");
  let answer:unknown;
  try {answer=JSON.parse(raw);if(hasDuplicateKeys(raw))return reject("invalid_json");}
  catch{return reject("invalid_json");}
  if(!integerTokens(raw))return reject("non_integer_number");
  if(!exact(answer,["claims"])||!Array.isArray(answer.claims))return reject("invalid_schema");
  if(answer.claims.length>total+1)return reject("too_many_claims");
  const seen=new Set<string>();
  for(const item of answer.claims){
    if(!exact(item,["key","value","sources"])||typeof item.key!=="string"){issues.push({code:"invalid_claim"});continue;}
    const key=item.key;
    if(!Object.hasOwn(expected,key)){issues.push({code:"unexpected_claim"});continue;}
    if(seen.has(key)){issues.push({code:"duplicate_claim",key});continue;}
    seen.add(key);
    const claim=expected[key];
    const valueOk=item.value===claim.value;
    const refs=item.sources;
    const sourcesOk=Array.isArray(refs)&&refs.length===claim.sources.length&&new Set(refs).size===refs.length&&refs.every(ref=>typeof ref==="string"&&claim.sources.includes(ref));
    if(!valueOk)issues.push({code:"wrong_value",key});
    if(!sourcesOk)issues.push({code:"wrong_sources",key});
    if(valueOk&&sourcesOk)matched++;
  }
  for(const key of Object.keys(expected).sort())if(!seen.has(key))issues.push({code:"missing_claim",key});
  return finish();
}

export function sampleAnswer(id:CaseId):string {
  return JSON.stringify({claims:Object.entries(cases[id].expected).map(([key,claim])=>({key,...claim}))},null,2);
}
