import {expect,it} from "vitest";
import {intent,estimate} from "./intent";

it("preserves local model and normalizes decimal limits",()=>{
  expect(intent("local:qwen:7b","0.1000","price")).toEqual({operation:"local",model:"qwen:7b",limit:"0.10",policy:"price"});
  expect(intent("stats","10","balanced")?.operation).toBe("stats");
  for(const name of ["local:","local","unknown","constructor"]) expect(intent(name,"1","price")).toBeNull();
  for(const limit of ["0","10.01","Infinity","0.001","-1"]) expect(intent("count",limit,"price")).toBeNull();
  expect(intent("count","1","unknown")).toBeNull();
});
it("charges energy even without demand and bounds inputs",()=>{
  expect(estimate(150,8,30,0.3,0,1)?.net).toBeCloseTo(-10.8);
  expect(estimate(150,8,30,0.3,50,1)?.net).toBeCloseTo(109.2);
  expect(estimate(150,25,30,0.3,50,1)).toBeNull();
  expect(estimate(150,8,30,0.3,101,1)).toBeNull();
  expect(estimate(NaN,8,30,0.3,50,1)).toBeNull();
});

it("calculates electricity break-even only when assumed paid hours are positive",()=>{
  const example=estimate(150,8,30,0.3,25,0.18);
  expect(example?.paidHours).toBe(60);
  expect(example?.cost).toBeCloseTo(10.8);
  expect(example?.breakEven).toBeCloseTo(0.18);
  expect(example?.net).toBeCloseTo(0);
  expect(estimate(150,8,30,0.3,0,1)?.breakEven).toBeNull();
  expect(estimate(150,0,30,0.3,25,1)?.breakEven).toBeNull();
  expect(estimate(150,8,30,0,25,1)?.breakEven).toBe(0);
  expect(estimate(1e300,1,1,1,1e-100,0)?.breakEven).toBeNull();
});
