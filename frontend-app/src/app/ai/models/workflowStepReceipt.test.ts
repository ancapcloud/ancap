import {describe,it,expect} from "vitest";
import {readStepReceipts} from "./workflowStepReceipt";
const a="b21354ec-667f-418c-92b8-d2b627cbc446", b="b21354ec-667f-418c-92b8-d2b627cbc447", c="b21354ec-667f-418c-92b8-d2b627cbc448";
const first={position:1,planned_offer_id:a,planned_model:"primary",recorded_offer_id:null,recorded_model:null};
const second={position:2,planned_offer_id:b,planned_model:"planned",recorded_offer_id:c,recorded_model:"backup"};
describe("Workflow step evidence",()=>{
  it("preserves a partial out-of-order response and does not infer a result from a quote",()=>{
    expect(readStepReceipts([first,{...second,seller:"private"}])).toEqual([first,second]);
  });
  it("rejects inconsistent or missing actual model evidence",()=>{
    for(const row of [{...second,recorded_model:null},{...second,recorded_offer_id:null},{...second,recorded_model:undefined},{...second,recorded_offer_id:"not-an-id"}])
      expect(readStepReceipts([first,row])).toEqual([]);
  });
  it("rejects missing, duplicate, reordered, malformed or oversized step records",()=>{
    for(const value of [undefined,[],[first],[second,first],[first,first],[first,null],[first,{...second,planned_model:{}}],[first,{...second,planned_model:"x".repeat(101)}]])
      expect(readStepReceipts(value)).toEqual([]);
  });
});
