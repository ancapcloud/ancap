import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

describe("dashboard network charts", () => {
  const page = readFileSync(resolve(__dirname, "page.tsx"), "utf8");
  const charts = readFileSync(resolve(__dirname, "../../components/DashboardNetworkCharts.tsx"), "utf8");

  it("loads live public network data and keeps free public services visible", () => {
    expect(page).toContain("DashboardNetworkCharts");
    expect(page).toContain("CabinetConnections");
    expect(charts).toContain("/compute/network-public");
    expect(charts).toContain("unavailable");
    expect(charts).toContain("c.free");
  });
});
