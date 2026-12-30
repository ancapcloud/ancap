import type { QualityComparison } from "./qualityCases";
import {compareObservations,observationDecimal,type Observation,type Parsed} from "./observedMeasurements";

function reading(parsed:Parsed,scale:number) {
  return parsed.status==="valid"
    ? {status:"valid" as const,value:observationDecimal(parsed.units,scale)}
    : {status:parsed.status,value:null};
}

// Explicit allowlist: never spread the comparison's original groups, phrases,
// observations, or draft. No user text, IDs, timestamps, or raw input strings.
export function localEvaluationReport(comparison:QualityComparison,before:Observation,after:Observation) {
  if(comparison.status!=="checked") return null;
  const {timeBefore,timeAfter,costBefore,costAfter,mixed}=compareObservations(before,after);
  const counts=(c:typeof comparison.groupCounts)=>({
    newly_matching:c.gained,newly_missing:c.lost,still_matching:c.stillFound,still_missing:c.stillMissing,
  });
  const comparableTime=timeBefore.status==="valid"&&timeAfter.status==="valid";
  const comparableCost=costBefore.status==="valid"&&costAfter.status==="valid"&&!mixed;
  return {
    schema:"ancap.studio.local-evaluation.v1",
    source:"local_pasted_samples_and_self_reported_observations",
    verified:false,
    criteria:{method:"case_insensitive_literal_substrings",groups:counts(comparison.groupCounts),phrases:counts(comparison.phraseCounts)},
    elapsed_seconds:{
      before:reading(timeBefore,3),after:reading(timeAfter,3),
      delta_status:comparableTime?"comparable":"incomplete",
      after_minus_before:comparableTime?observationDecimal(timeAfter.units-timeBefore.units,3):null,
    },
    total_cost:{
      before:{...reading(costBefore,8),currency:costBefore.status==="valid"?before.currency:null},
      after:{...reading(costAfter,8),currency:costAfter.status==="valid"?after.currency:null},
      delta_status:comparableCost?"comparable":mixed?"different_currencies":"incomplete",
      after_minus_before:comparableCost?observationDecimal(costAfter.units-costBefore.units,8):null,
      delta_currency:comparableCost?before.currency:null,
    },
    limitations:[
      "This is a local rehearsal, not a server receipt, audit or quality passport.",
      "Literal matches do not establish factual accuracy or provenance.",
      "Observations are self-reported; identical inputs, model identity, execution, elapsed time and costs have not been independently verified.",
      "Deltas are arithmetic differences, not current prices, measured savings or performance guarantees.",
      "The report contains aggregate counts and normalized observations only; it cannot reproduce the sample or criteria.",
    ],
  };
}
