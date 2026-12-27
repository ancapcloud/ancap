import { describe, expect, it } from "vitest";
import { agencySteps } from "./agencySteps";

describe("agency workflows", () => {
  for (const role of ["sales", "quality"] as const) {
    for (const ru of [true, false]) {
      it(role + " " + (ru ? "ru" : "en") + " fits workflow limits and keeps data in step one", () => {
        const input = "x".repeat(350);
        const steps = agencySteps(role, input, ru)!;
        expect(steps).toHaveLength(2);
        expect(steps.every(s => s.length <= 500)).toBe(true);
        expect(steps[0]).toContain(input);
        expect(steps[1]).not.toContain(input);
        for (const bad of [" ", "a\0b", input + "x"]) expect(agencySteps(role, bad, ru)).toBeNull();
      });
    }
  }
});
