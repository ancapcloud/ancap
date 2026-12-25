import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { connectEarnByLang } from "@/locales/connectEarn";

describe("connect and earn page", () => {
  const page = readFileSync(resolve(__dirname, "page.tsx"), "utf8");
  const help = readFileSync(resolve(__dirname, "../computer-help/page.tsx"), "utf8");
  const models = readFileSync(resolve(__dirname, "../ai/models/ComputeNodes.tsx"), "utf8");
  const cabinet = readFileSync(resolve(__dirname, "../dashboard/CabinetConnections.tsx"), "utf8");
  const nav = readFileSync(resolve(__dirname, "../../components/Navigation.tsx"), "utf8");
  const footer = readFileSync(resolve(__dirname, "../../components/WorkflowPresentation.tsx"), "utf8");
  const llms = readFileSync(resolve(__dirname, "../llms.txt/route.ts"), "utf8");
  const terms = readFileSync(resolve(__dirname, "../../locales/legal.ts"), "utf8");
  const hub = readFileSync(resolve(__dirname, "../ai/page.tsx"), "utf8");

  it("shows honest rates, recorded earnings, consent, and one command", () => {
    expect(page).toContain("/connect-earn/me");
    expect(page).toContain("NodeConsent");
    expect(page).toContain("NodeControls");
    expect(page).toContain("/legal/terms");
    expect(page).toContain("earned_acp");
    expect(page).not.toContain("estimated_acp");
    expect(page).not.toContain("ANCAP_NODE_TOKEN");
    expect(connectEarnByLang.en.rate).toBe("1 EUR = 100 ACP");
    expect(connectEarnByLang.en.computeSplit).toContain("95%");
    expect(connectEarnByLang.en.noGuarantee).toContain("does not promise");
    expect(connectEarnByLang.ru.earningsLead).toContain("Оценка");
    expect(help).toContain('href="/connect-earn"');
    expect(models).toContain('href="/connect-earn"');
    expect(cabinet).toContain('href="/connect-earn"');
    expect(nav).toContain('href: "/connect-earn"');
    expect(footer).toContain('href="/connect-earn"');
    expect(llms).toContain("/connect-earn");
    expect(llms).toContain("/ai/models");
    expect(terms).toContain("/connect-earn");
    expect(hub).toContain('"/connect-earn"');
    expect(hub).toContain('"/computer-help"');
  });
});
