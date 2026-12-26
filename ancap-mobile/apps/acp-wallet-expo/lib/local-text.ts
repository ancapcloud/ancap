// Foreground only. Neither text nor results are sent to the coordinator.
export const textModes = {Eco: 2000, Balanced: 8000, Maximum: 20000};

export function localStats(input: string, mode: keyof typeof textModes) {
  const sample = input.slice(0, textModes[mode]).trim();
  const words = sample ? sample.toLowerCase().split(/\s+/) : [];
  return {words: words.length, unique: new Set(words).size, truncated: input.length > textModes[mode]};
}

// Small offline, rule-based classifier. Do not send private text to other nodes.
export function classifyText(input:string, mode:keyof typeof textModes) {
  const text=input.slice(0,textModes[mode]).toLowerCase();
  const patterns={
    invoice:/invoice|rechnung|оплат|рахунок|счёт|квитанц|iban|發票/,
    meeting:/meeting|termin|встреч|зустріч|конференц|zoom|會議/,
    support:/error|fehler|ошиб|помилк|support|сбой|錯誤/,
  };
  return (Object.keys(patterns) as (keyof typeof patterns)[]).filter(key=>patterns[key].test(text));
}
