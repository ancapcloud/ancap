import { describe, expect, it } from "vitest";
import { dashboardNetworkView, formatRam, pageCount } from "../dashboardNetwork";
import { dashboardNetworkByLang } from "@/locales/dashboardNetwork";
import type { Language } from "@/locales/translations";

const langs: Language[] = ["en", "ru", "uk", "de", "zh-Hant"];

const measured = {
  measured: true,
  online: 1,
  idle: 1,
  cpu_threads: 12,
  gpus: 1,
  free_ram_mb: 33113,
  cpu_reported: true,
  gpu_reported: true,
  ram_reported: true,
  models: ["qwen2.5:3b"],
  reserve: "thin" as const,
  eur_acp_rate: 100,
  public_chat_free: true,
  computer_help_free: true,
};

describe("dashboard live network charts", () => {
  it("shows unknown when nothing is measured and never invents capacity", () => {
    expect(dashboardNetworkView(null)).toMatchObject({
      measured: false,
      online: null,
      idle: null,
      cpu_threads: null,
      gpus: null,
      free_ram_mb: null,
      models: [],
      reserve: "unknown",
    });
    expect(
      dashboardNetworkView({
        ...measured,
        measured: false,
        online: 0,
        idle: 0,
        cpu_threads: 0,
        gpus: 0,
        free_ram_mb: 0,
        cpu_reported: false,
        gpu_reported: false,
        ram_reported: false,
        models: [],
        reserve: "unknown",
      }).online,
    ).toBeNull();
  });

  it("keeps reported live figures and hides GPU when it was not reported", () => {
    const view = dashboardNetworkView(measured);
    expect(view.online).toBe(1);
    expect(view.idle).toBe(1);
    expect(view.cpu_threads).toBe(12);
    expect(view.gpus).toBe(1);
    expect(view.free_ram_mb).toBe(33113);
    expect(
      dashboardNetworkView({
        ...measured,
        gpus: 0,
        gpu_reported: false,
      }).gpus,
    ).toBeNull();
  });

  it("treats a measured empty spare pool as zero spare capacity", () => {
    const view = dashboardNetworkView({
      ...measured,
      idle: 0,
      cpu_threads: 0,
      gpus: 0,
      free_ram_mb: 0,
      gpu_reported: true,
    });
    expect(view.online).toBe(1);
    expect(view.idle).toBe(0);
    expect(view.cpu_threads).toBe(0);
    expect(view.gpus).toBe(0);
    expect(view.free_ram_mb).toBe(0);
  });

  it("does not invent account totals from a missing page", () => {
    expect(pageCount(null)).toBeNull();
    expect(pageCount({ items: [{ id: "a" }], next_cursor: "more" })).toEqual({
      count: 1,
      more: true,
    });
    expect(formatRam(33113)).toBe("32.3 GiB");
  });

  it("keeps honest copy in every dashboard language", () => {
    for (const lang of langs) {
      const copy = dashboardNetworkByLang[lang];
      expect(copy.title.length).toBeGreaterThan(0);
      expect(copy.unavailable.length).toBeGreaterThan(0);
      expect(copy.rate).toBe("1 EUR = 100 ACP");
      expect(copy.free.length).toBeGreaterThan(0);
    }
  });
});
