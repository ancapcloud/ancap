import { describe, it, expect } from "vitest";
import { editorRevisionStatus } from "./editorRevisionStatus";

const saved={name:"Report",project_id:"p",steps:[{slug:"brief",inputs:{a:1,b:2}}],inputs:{custom:"keep"},coin_ids:["btc","eth"],require_review:true,connection_ids:[],provider_connection_id:null,test_cases:[{name:"Exact",required_text:["one, two"]}]};
const editor={...saved,steps:[{slug:"brief",inputs:{b:2,a:1}}],inputs:{custom:"keep",language:"en",task_description:"",project_name:"Renamed project"}};

describe("editor revision status",()=>{
  it("ignores only loaded UI defaults and derived project name",()=>{
    expect(editorRevisionStatus(editor,saved,"en")).toBe("same");
    expect(editorRevisionStatus(editor,{...saved,inputs:{custom:"keep",project_name:"Old project"}},"en")).toBe("same");
  });
  it("reports changes for mutable fields and returns to same after reverting",()=>{
    for(const d of [{...editor,name:"Edited"},{...editor,project_id:"q"},{...editor,steps:[{...editor.steps[0],model_offer_id:"offer"}]},{...editor,inputs:{...editor.inputs,language:"de"}},{...editor,inputs:{...editor.inputs,task_description:"New"}},{...editor,inputs:{...editor.inputs,custom:"lost"}},{...editor,connection_ids:["delivery"]},{...editor,provider_connection_id:"provider"},{...editor,require_review:false},{...editor,coin_ids:["eth","btc"]},{...editor,test_cases:[{name:"Different",required_text:["one","two"]}]}]) {
      expect(editorRevisionStatus(d,saved,"en")).toBe("changed");
    }
    expect(editorRevisionStatus(editor,saved,"en")).toBe("same");
  });
  it("does not report a match for missing or unbounded comparisons",()=>{
    expect(editorRevisionStatus(editor,undefined,"en")).toBe("unknown");
    const big={...saved,inputs:{nested:Array.from({length:50001},()=>0)}};
    expect(editorRevisionStatus(structuredClone(big),big,"en")).toBe("unknown");
  });
});
