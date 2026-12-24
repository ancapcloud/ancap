import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

describe("cabinet connections view", () => {
  const source = readFileSync(resolve(__dirname, "CabinetConnections.tsx"), "utf8");
  const page = readFileSync(resolve(__dirname, "devices/page.tsx"), "utf8");
  const dashboard = readFileSync(resolve(__dirname, "page.tsx"), "utf8");

  it("lists stored devices and AI from the cabinet endpoint", () => {
    expect(source).toContain("/cabinet/connections");
    expect(source).toContain("installed_unregistered");
    expect(source).toContain("registered_never_seen");
    expect(source).toContain("1 EUR = 100 ACP");
    expect(source).toContain("Установлен, узел не зарегистрирован");
    expect(source).toContain("Зарегистрированный вычислительный узел");
    expect(source).toContain("unknown");
    expect(source).toContain("неизвестно");
    expect(source).toContain("/compute/nodes/");
    expect(source).toContain("NodeJoinPanel");
    expect(source).toContain("paused");
    expect(source).toContain("dropped");
    expect(source).toContain("The system continues on the remaining nodes.");
    expect(source).toContain("Система продолжает работу на оставшихся узлах.");
    expect(source).toContain("Copy start command");
    expect(page).toContain("CabinetConnections");
    expect(dashboard).toContain("CabinetConnections");
  });
});
