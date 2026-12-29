import { describe, expect, it } from "vitest";
import { emptyListingPackForm, listingPackInputs, readListingPackForm } from "./listingPackInputs";

describe("evidence-only token listing input", () => {
  it("does not submit any default facts", () => {
    expect(listingPackInputs(emptyListingPackForm())).toEqual({});
  });

  it("preserves supplied form fields and omits blanks", () => {
    const form = readListingPackForm({ project_name: "Example", chain: "ExampleNet", token_utility: "  Buyer claim " });
    expect(form).not.toBeNull();
    expect(listingPackInputs(form!)).toEqual({ project_name: "Example", chain: "ExampleNet", token_utility: "Buyer claim" });
    expect(form?.audience).toBe("");
  });

  it.each([
    { token: "reference" }, { chain: 12 }, { source_urls: ["example"] },
    { project_name: null }, ["value"], null,
  ])("keeps unsupported prefill in JSON instead of discarding it", (input) => {
    expect(readListingPackForm(input)).toBeNull();
  });
});
