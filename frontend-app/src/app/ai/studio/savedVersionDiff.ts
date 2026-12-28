export type ChangeStatus = "same" | "changed" | "unknown";
const sections = ["name","project_id","inputs","coin_ids","require_review","connection_ids",
  "provider_connection_id","test_cases","steps"] as const;
type Section = typeof sections[number] | "other";
type StepChange = {position:number;status:ChangeStatus|"added"|"removed";template?:ChangeStatus;inputs?:ChangeStatus;model?:ChangeStatus};

function record(value:unknown):value is Record<string,unknown>{
  return !!value&&typeof value==="object"&&!Array.isArray(value);
}

// Saved definitions are JSON. Compare keys independent of object order, but
// keep array order (especially workflow steps and test expectations) exact.
// An exceptionally large/deep object is not declared equal on exhaustion.
export function compareJson(a:unknown,b:unknown):ChangeStatus {
  const pending:[unknown,unknown][]=[[a,b]];
  let visited=0;
  while(pending.length){
    if(++visited>50000)return "unknown";
    const [left,right]=pending.pop()!;
    if(left===right)continue;
    if(Array.isArray(left)||Array.isArray(right)){
      if(!Array.isArray(left)||!Array.isArray(right)||left.length!==right.length)return "changed";
      if(pending.length+left.length>50000)return "unknown";
      for(let i=0;i<left.length;i++)pending.push([left[i],right[i]]);
    }else if(record(left)&&record(right)){
      const keys=Object.keys(left),other=Object.keys(right);
      if(keys.length!==other.length||keys.some(k=>!Object.hasOwn(right,k)))return "changed";
      if(pending.length+keys.length>50000)return "unknown";
      for(const k of keys)pending.push([left[k],right[k]]);
    }else return "changed";
  }
  return "same";
}

export function compareSavedDefinitions(base:unknown,selected:unknown){
  if(!record(base)||!record(selected)||!Array.isArray(base.steps)||!Array.isArray(selected.steps)||
     base.steps.length>5||selected.steps.length>5)return null;
  const rows:{section:Section;status:ChangeStatus}[]=sections.map(section=>({
    section,status:compareJson(base[section],selected[section]),
  }));
  const remaining=(value:Record<string,unknown>)=>Object.fromEntries(
    Object.entries(value).filter(([key])=>!(sections as readonly string[]).includes(key)));
  rows.push({section:"other",status:compareJson(remaining(base),remaining(selected))});
  const steps:StepChange[]=[];
  for(let i=0;i<Math.max(base.steps.length,selected.steps.length);i++){
    const position=i+1,left:unknown=base.steps[i],right:unknown=selected.steps[i];
    if(i>=base.steps.length){steps.push({position,status:"added"});continue;}
    if(i>=selected.steps.length){steps.push({position,status:"removed"});continue;}
    if(!record(left)||!record(right)){steps.push({position,status:"unknown"});continue;}
    steps.push({position,status:compareJson(left,right),template:compareJson(left.slug,right.slug),
      inputs:compareJson(left.inputs,right.inputs),model:compareJson(left.model_offer_id,right.model_offer_id)});
  }
  // No definition, input value, connection ID, credential or result leaves
  // this function. The caller displays positional structural differences only.
  return {rows,steps};
}
