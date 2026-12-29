export function intent(name: string, limit: string, policy: string) {
  const local = name.startsWith("local:");
  const operation = local ? "local" : name;
  const model = local ? name.slice(6) : "";
  if (!["count","stats","lengths","qwen","coder","local"].includes(operation)
      || (local && (!model.trim() || model.length > 128 || /[\x00-\x1f]/.test(model)))
      || name === "local" || !["balanced","price","reliability"].includes(policy)
      || !/^\d+(?:\.\d+)?$/.test(limit) || Number(limit)<0.01 || Number(limit)>10
      || Math.round(Number(limit)*100)/100 !== Number(limit)) return null;
  return {operation, model, limit:Number(limit).toFixed(2), policy};
}

export function estimate(watts:number, hours:number, days:number, rate:number, paidPercent:number, reward:number) {
  if (![watts,hours,days,rate,paidPercent,reward].every(n=>Number.isFinite(n)&&n>=0)
      || hours>24 || days>31 || !Number.isInteger(days) || paidPercent>100) return null;
  const energy=watts*hours*days/1000;
  const cost=energy*rate;
  const paidHours=hours*days*paidPercent/100;
  const gross=paidHours*reward;
  if (![energy,cost,gross].every(Number.isFinite)) return null;
  const threshold=paidHours>0 ? cost/paidHours : null;
  const breakEven=threshold!==null && Number.isFinite(threshold) ? threshold : null;
  return {energy,cost,gross,net:gross-cost,paidHours,breakEven};
}
