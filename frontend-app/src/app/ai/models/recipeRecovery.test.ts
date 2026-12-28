import {describe,expect,it} from "vitest";
import {restoreRecipeSubmission,persistRecipeSubmission,clearRecipeSubmission,type RecipeSubmission} from "./recipeRecovery";
import {matchesSubmittedSubscription} from "./checkoutRecovery";
const order:RecipeSubmission={kind:"order",quoteId:"quote"};
const subscription={id:"request",recipeId:"recipe",intervalHours:24,perRun:"27.00",capAcp:"54.00"};
const schedule:RecipeSubmission={kind:"subscription",subscription};
function memory(){
  const data=new Map<string,string>();
  const source=()=>({getItem:(key:string)=>data.get(key)??null,setItem:(key:string,value:string)=>{data.set(key,value);},removeItem:(key:string)=>{data.delete(key);}});
  return {data,source};
}
describe("recipe submission recovery",()=>{
  it("uses a single buyer-scoped guard for both paid paths",()=>{
    const {source,data}=memory();
    expect(persistRecipeSubmission("buyer",order,source)).toBe(true);
    expect(restoreRecipeSubmission("buyer",source)).toEqual({status:"pending",submission:order});
    expect([...data.values()]).toEqual([JSON.stringify(order)]);
    expect(restoreRecipeSubmission("other",source)).toEqual({status:"empty"});
    expect(persistRecipeSubmission("buyer",schedule,source)).toBe(false);
    expect(clearRecipeSubmission("buyer",schedule,source)).toBe(false);
    expect(clearRecipeSubmission("buyer",order,source)).toBe(true);
    expect(persistRecipeSubmission("buyer",schedule,source)).toBe(true);
    expect([...data.values()]).toEqual([JSON.stringify(schedule)]);
    expect(clearRecipeSubmission("buyer",{kind:"subscription",subscription:{...subscription,capAcp:"55.00"}},source)).toBe(false);
    expect(clearRecipeSubmission("buyer",schedule,source)).toBe(true);
  });
  it("blocks corrupted, extra or malformed terms and storage errors",()=>{
    const {source,data}=memory();
    expect(persistRecipeSubmission("buyer",{kind:"subscription",subscription:{...subscription,intervalHours:0}},source)).toBe(false);
    expect(persistRecipeSubmission("buyer",schedule,source)).toBe(true);
    const key=[...data.keys()][0];
    data.set(key,JSON.stringify({...schedule,subscription:{...subscription,prompt:"not allowed"}}));
    expect(restoreRecipeSubmission("buyer",source)).toEqual({status:"blocked"});
    expect(persistRecipeSubmission("buyer",order,source)).toBe(false);
    expect(clearRecipeSubmission("buyer",schedule,source)).toBe(false);
    const denied=()=>{throw Error("denied");};
    expect(restoreRecipeSubmission("buyer",denied)).toEqual({status:"blocked"});
    expect(persistRecipeSubmission("buyer",order,denied)).toBe(false);
  });
  it("preserves the guard if deletion fails and refuses a failed write",()=>{
    const {source}=memory();
    expect(persistRecipeSubmission("buyer",order,()=>({...source(),setItem:()=>{throw Error();}}))).toBe(false);
    expect(persistRecipeSubmission("buyer",schedule,source)).toBe(true);
    expect(clearRecipeSubmission("buyer",schedule,()=>({...source(),removeItem:()=>{throw Error();}}))).toBe(false);
    expect(restoreRecipeSubmission("buyer",source)).toEqual({status:"pending",submission:schedule});
  });
  it("compares exact decimal cents, not coercion or rounded values",()=>{
    const row={id:"request",recipe_id:"recipe",interval_hours:24,per_run:"27.00000000",cap_acp:"54",status:"paused"};
    expect(matchesSubmittedSubscription(row,subscription)).toBe(true);
    for(const bad of ["0x36","54.00000000000000001","54e0"," 54 ",true,"54.01"]){
      expect(matchesSubmittedSubscription({...row,cap_acp:bad},subscription)).toBe(false);
    }
  });
});
