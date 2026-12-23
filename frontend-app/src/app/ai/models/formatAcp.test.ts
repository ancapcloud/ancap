import { describe, expect, it } from "vitest";
import { formatAcp } from "./formatAcp";

describe("formatAcp", () => {
  it("rounds long settlement amounts to two decimals", () => {
    expect(formatAcp("1.900000000000000000")).toBe("1.90");
    expect(formatAcp("0.100000000000000000")).toBe("0.10");
    expect(formatAcp("3.00")).toBe("3.00");
  });
  it("returns a dash for missing values", () => {
    expect(formatAcp(null)).toBe("—");
    expect(formatAcp("nope")).toBe("—");
  });
});
