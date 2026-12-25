import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

describe("node join pause ceiling and leave", () => {
  const controls = readFileSync(resolve(__dirname, "NodeOwnerControls.tsx"), "utf8");
  const nodes = readFileSync(resolve(__dirname, "ComputeNodes.tsx"), "utf8");
  const cabinet = readFileSync(resolve(__dirname, "../../dashboard/CabinetConnections.tsx"), "utf8");
  const help = readFileSync(resolve(__dirname, "../../computer-help/page.tsx"), "utf8");

  it("shows join, pause, ceiling and leave on the owner paths", () => {
    expect(controls).toContain("/controls");
    expect(controls).toContain("Pause");
    expect(controls).toContain("Пауза");
    expect(controls).toContain("The system continues on the remaining nodes.");
    expect(controls).toContain("Система продолжает работу на оставшихся узлах.");
    expect(cabinet).toContain("dropped");
    expect(cabinet).toContain("continues");
    expect(controls).toContain("Capacity ceiling");
    expect(controls).toContain("Потолок мощности");
    expect(controls).toContain("talks only to ANCAP");
    expect(controls).toContain("говорит только с ANCAP");
    expect(controls).toContain("!consent");
    expect(nodes).toContain("NodeControls");
    expect(nodes).toContain("NodeSafetyNote");
    expect(cabinet).toContain("NodeJoinPanel");
    expect(help).toContain("NodeJoinPanel");
    expect(controls).not.toContain("ANCAP_NODE_TOKEN");
    expect(nodes).not.toContain("ANCAP_NODE_TOKEN");
    expect(controls).toContain("token stays only on this computer");
  });
});
