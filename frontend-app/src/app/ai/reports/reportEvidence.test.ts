import {describe, expect, it} from "vitest";
import {inspectReportEvidence} from "./reportEvidence";

describe("report evidence Unicode contract", () => {
  it.each([
    "  наблюдение\n\t" + "🧪".repeat(20) + "  ",
    "🧪".repeat(4000),
    "\u3000"+"字".repeat(20)+"\u00a0",
    "🧪".repeat(19)+"字",
  ])("accepts valid multilingual evidence", value => {
    expect(inspectReportEvidence(value)).toEqual({count:[...value].length,issue:null});
  });
  it.each(["🧪".repeat(19)," ".repeat(4000),"x".repeat(19)+"\u3000","valid observation"+" ".repeat(100)])(
    "requires at least 20 non-edge-whitespace code points", value => {
      expect(inspectReportEvidence(value).issue).toBe("too_short");
    },
  );
  it.each(["🧪".repeat(4001)," "+"x".repeat(4000)])("rejects excess total length instead of truncating", value => {
    expect(inspectReportEvidence(value)).toEqual({count:4001,issue:"too_long"});
  });
  it.each(["\0","\x01","\x7f","\u0085","\ud800","\udfff"])("rejects invalid text characters", suffix => {
    expect(inspectReportEvidence("Valid synthetic observation"+suffix).issue).toBe("invalid_characters");
  });
});
