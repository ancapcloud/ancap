export type Currency = "EUR" | "ACP";
export type Observation = { seconds: string; cost: string; currency: Currency };
export const emptyObservation = (): Observation => ({seconds:"",cost:"",currency:"EUR"});

export type Parsed = { status:"empty" | "invalid" } | { status:"valid"; units:bigint };

// No floating-point arithmetic, exponent notation, thousands separators or
// implicit zeros. Accept a decimal point or comma, not both.
export function parseObservation(raw:string, kind:"time"|"cost"):Parsed {
  if(raw==="") return {status:"empty"};
  const scale=kind==="time"?3:8;
  const pattern=new RegExp(`^[0-9]{1,9}(?:[.,][0-9]{1,${scale}})?$`);
  if(raw.length>10+scale||raw.trim()!==raw||!pattern.test(raw)) return {status:"invalid"};
  const [whole,fraction=""]=raw.split(/[.,]/);
  const units=BigInt(whole)*10n**BigInt(scale)+BigInt(fraction.padEnd(scale,"0"));
  if(kind==="time"&&units===0n) return {status:"invalid"};
  return {status:"valid",units};
}

export function observationDecimal(units:bigint, scale:number):string {
  const sign=units<0n?"-":"";
  const digits=(units<0n?-units:units).toString().padStart(scale+1,"0");
  const fraction=digits.slice(-scale).replace(/0+$/,"");
  return sign+digits.slice(0,-scale)+(fraction?"."+fraction:"");
}

function formatDelta(units:bigint, scale:number):string {
  const amount=observationDecimal(units,scale);
  return units<0n?"−"+amount.slice(1):units>0n?"+"+amount:amount;
}

export function compareObservations(before:Observation,after:Observation) {
  const timeBefore=parseObservation(before.seconds,"time");
  const timeAfter=parseObservation(after.seconds,"time");
  const costBefore=parseObservation(before.cost,"cost");
  const costAfter=parseObservation(after.cost,"cost");
  const mixed=before.currency!==after.currency&&costBefore.status==="valid"&&costAfter.status==="valid";
  return {
    timeBefore,timeAfter,costBefore,costAfter,mixed,
    timeDelta:timeBefore.status==="valid"&&timeAfter.status==="valid"
      ?formatDelta(timeAfter.units-timeBefore.units,3):null,
    costDelta:!mixed&&costBefore.status==="valid"&&costAfter.status==="valid"
      ?formatDelta(costAfter.units-costBefore.units,8):null,
  };
}
