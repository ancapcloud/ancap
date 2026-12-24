import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

describe("owner model class consent", () => {
  const consent = readFileSync(resolve(__dirname, "NodeModelClassConsent.tsx"), "utf8");
  const nodes = readFileSync(resolve(__dirname, "ComputeNodes.tsx"), "utf8");
  const join = readFileSync(resolve(__dirname, "NodeOwnerControls.tsx"), "utf8");
  const earn = readFileSync(resolve(__dirname, "../../connect-earn/page.tsx"), "utf8");
  const terms = readFileSync(resolve(__dirname, "../../../locales/legal.ts"), "utf8");

  it("lets the owner accept or refuse a checked model class", () => {
    expect(consent).toContain("/model-intake");
    expect(consent).toContain("/model-class-consent");
    expect(consent).toContain("accepted");
    expect(consent).toContain("Refuse");
    expect(consent).toContain("Отказать");
    expect(consent).toContain("talks only to ANCAP");
    expect(nodes).toContain("NodeModelClassConsent");
    expect(nodes).toContain("Check model");
    expect(join).toContain("NodeModelClassConsent");
    expect(earn).toContain("NodeModelClassConsent");
    expect(terms).toContain("A failed check does not become the live model");
    expect(terms).toContain("Неудачная проверка не становится рабочей моделью");
  });
});
