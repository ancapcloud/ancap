import {describe,expect,it} from "vitest";
import {restoreWorkflowQuote,persistWorkflowQuote,clearWorkflowQuote} from "./workflowRecovery";

function memory(){
  const data=new Map<string,string>();
  const source=()=>({getItem:(key:string)=>data.get(key)??null,
    setItem:(key:string,value:string)=>{data.set(key,value);},
    removeItem:(key:string)=>{data.delete(key);}});
  return {data,source};
}
describe("paid Workflow tab recovery",()=>{
  it("persists only the quote identifier, restores by buyer and never overwrites",()=>{
    const {data,source}=memory();
    expect(persistWorkflowQuote("buyer","old-order",source)).toBe(true);
    expect([...data.values()]).toEqual(["old-order"]);
    expect(restoreWorkflowQuote("buyer",source)).toEqual({status:"pending",quoteId:"old-order"});
    expect(restoreWorkflowQuote("other",source)).toEqual({status:"empty"});
    expect(persistWorkflowQuote("buyer","new-order",source)).toBe(false);
    expect(clearWorkflowQuote("other","old-order",source)).toBe(false);
    expect(clearWorkflowQuote("buyer","different",source)).toBe(false);
    expect(clearWorkflowQuote("buyer","old-order",source)).toBe(true);
    expect(restoreWorkflowQuote("buyer",source)).toEqual({status:"empty"});
  });
  it("fails closed for malformed data or inaccessible storage",()=>{
    const {data,source}=memory();
    expect(persistWorkflowQuote("buyer","../orders",source)).toBe(false);
    expect(persistWorkflowQuote("buyer","quote",source)).toBe(true);
    const key=[...data.keys()][0];
    data.set(key,"not a quote");
    expect(restoreWorkflowQuote("buyer",source)).toEqual({status:"blocked"});
    expect(persistWorkflowQuote("buyer","another",source)).toBe(false);
    expect(clearWorkflowQuote("buyer","quote",source)).toBe(false);
    const denied=()=>{throw Error("denied");};
    expect(restoreWorkflowQuote("buyer",denied)).toEqual({status:"blocked"});
    expect(persistWorkflowQuote("buyer","quote",denied)).toBe(false);
  });
  it("does not unlock if writing or removing throws",()=>{
    const {source}=memory();
    const denied=()=>({...source(),setItem:()=>{throw Error("denied");}});
    expect(persistWorkflowQuote("buyer","quote",denied)).toBe(false);
    expect(persistWorkflowQuote("buyer","quote",source)).toBe(true);
    const noRemove=()=>({...source(),removeItem:()=>{throw Error("denied");}});
    expect(clearWorkflowQuote("buyer","quote",noRemove)).toBe(false);
    expect(restoreWorkflowQuote("buyer",source)).toEqual({status:"pending",quoteId:"quote"});
  });
});
