import {describe,expect,it} from "vitest";
import {compareObservations,emptyObservation,parseObservation} from "./observedMeasurements";

describe("local observed measurements",()=>{
  it("does not turn blank or invalid values into zero",()=>{
    expect(parseObservation("","cost")).toEqual({status:"empty"});
    for(const input of [" ","-1","+1","1e3","1,000.00","0.000000001","1000000000","Infinity","NaN","1\n","1,","０"]) {
      expect(parseObservation(input,"cost")).toEqual({status:"invalid"});
    }
    expect(parseObservation("0","time")).toEqual({status:"invalid"});
    expect(parseObservation("0.0001","time")).toEqual({status:"invalid"});
    expect(parseObservation("0","cost")).toEqual({status:"valid",units:0n});
  });
  it("accepts precise observed values with either decimal separator",()=>{
    expect(parseObservation("0,001","time")).toEqual({status:"valid",units:1n});
    expect(parseObservation("999999999.99999999","cost")).toEqual({status:"valid",units:99999999999999999n});
  });
  it("calculates exact after-minus-before without rounding or percentages",()=>{
    const result=compareObservations({seconds:"3.125",cost:"0.30000001",currency:"EUR"},{seconds:"2,1",cost:"0.1",currency:"EUR"});
    expect(result.timeDelta).toBe("−1.025");
    expect(result.costDelta).toBe("−0.20000001");
    expect(compareObservations({seconds:"0.001",cost:"0",currency:"ACP"},{seconds:"1",cost:"0.00000001",currency:"ACP"})).toMatchObject({timeDelta:"+0.999",costDelta:"+0.00000001"});
    expect(compareObservations({seconds:"1",cost:"0",currency:"EUR"},{seconds:"1.000",cost:"0,0",currency:"EUR"})).toMatchObject({timeDelta:"0",costDelta:"0"});
  });
  it("never converts currencies or compares incomplete observations",()=>{
    expect(compareObservations({seconds:"1",cost:"0",currency:"ACP"},{seconds:"2",cost:"0",currency:"EUR"})).toMatchObject({mixed:true,costDelta:null,timeDelta:"+1"});
    expect(compareObservations(emptyObservation(),{seconds:"2",cost:"0",currency:"EUR"})).toMatchObject({mixed:false,costDelta:null,timeDelta:null});
    expect(compareObservations({seconds:"bad",cost:"0.1",currency:"EUR"},{seconds:"2",cost:"invalid",currency:"EUR"})).toMatchObject({mixed:false,costDelta:null,timeDelta:null});
  });
});
