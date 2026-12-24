import { describe, expect, it } from "vitest";
import { publicPowerView } from "../homeNetworkPower";
import { homeNetworkPowerByLang } from "@/locales/homeNetworkPower";
import type { Language } from "@/locales/translations";

const langs: Language[] = ["en", "ru", "uk", "de", "zh-Hant"];

describe("homepage measured network power", () => {
  it("shows unknown when nothing is measured and never invents capacity", () => {
    expect(publicPowerView(null)).toEqual({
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
      publicPowerView({
        measured: false,
        online: 0,
        idle: 0,
        cpu_threads: 0,
        gpus: 0,
        free_ram_mb: 0,
        models: [],
        reserve: "unknown",
        eur_acp_rate: 100,
        public_chat_free: true,
        computer_help_free: true,
      }).online,
    ).toBeNull();
  });

  it("keeps measured zeros and reported models", () => {
    const view = publicPowerView({
      measured: true,
      online: 1,
      idle: 0,
      cpu_threads: 0,
      gpus: 0,
      free_ram_mb: 0,
      models: ["qwen2.5:3b"],
      reserve: "thin",
      eur_acp_rate: 100,
      public_chat_free: true,
      computer_help_free: true,
    });
    expect(view.online).toBe(1);
    expect(view.cpu_threads).toBe(0);
    expect(view.models).toEqual(["qwen2.5:3b"]);
    expect(view.reserve).toBe("thin");
  });

  it("keeps honest copy in every homepage language", () => {
    for (const lang of langs) {
      const copy = homeNetworkPowerByLang[lang];
      expect(copy.title.length).toBeGreaterThan(0);
      expect(copy.rate).toBe("1 EUR = 100 ACP");
      expect(copy.free.length).toBeGreaterThan(0);
      expect(copy.unknown.length).toBeGreaterThan(0);
    }
  });
});
