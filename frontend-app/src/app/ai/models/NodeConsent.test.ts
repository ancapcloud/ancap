import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

describe("node consent before join", () => {
  const consent = readFileSync(resolve(__dirname, "NodeConsent.tsx"), "utf8");
  const nodes = readFileSync(resolve(__dirname, "ComputeNodes.tsx"), "utf8");
  const cabinet = readFileSync(resolve(__dirname, "../../dashboard/CabinetConnections.tsx"), "utf8");
  const help = readFileSync(resolve(__dirname, "../../computer-help/page.tsx"), "utf8");
  const terms = readFileSync(resolve(__dirname, "../../../locales/legal.ts"), "utf8");
  const views = readFileSync(resolve(__dirname, "../../../components/legal/LegalViews.tsx"), "utf8");

  it("requires recorded consent and shows terms on join paths", () => {
    expect(consent).toContain("/compute/node-consent");
    expect(consent).toContain("/legal/terms");
    expect(consent).toContain("Silence, installing the agent alone");
    expect(consent).toContain("Молчание, одна установка агента");
    expect(nodes).toContain("NodeConsent");
    expect(nodes).toContain("!consent");
    expect(cabinet).toContain("NodeJoinPanel");
    expect(help).toContain("NodeJoinPanel");
    expect(help).toContain("/legal/terms");
    expect(views).toContain("length: 23");
    expect(terms).toContain("t22Title");
    expect(terms).toContain("t23Title");
    expect(terms).toContain("These Terms do not authorize infection");
    expect(terms).toContain("ACP is paid only for completed useful work");
  });
  it("records a separate, initially unchecked model download permission", () => {
    expect(consent).toContain("const [modelDownload, setModelDownload] = useState(false)");
    expect(consent).toContain('name="model_download"');
    expect(consent).toContain("checked={modelDownload}");
    expect(consent).toContain("model_download: modelDownload");
    for (const clause of [
      "unified_system",
      "spare_capacity",
      "acp_completed_work",
      "checked_model_classes",
      "pause_and_ceiling",
      "reassembly_opted_in",
    ]) {
      expect(consent).toContain(`"${clause}"`);
    }
  });
});
