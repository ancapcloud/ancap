"use client";

import * as React from "react";
import Link from "next/link";
import { useLanguage } from "./LanguageProvider";

type CookieChoice = {
  necessary: true;
  analytics: boolean;
  marketing: boolean;
  savedAt: string;
};

const STORAGE_KEY = "ancap_cookie_consent_v1";

function loadAnalytics(choice: CookieChoice | null) {
  const id = "GTM-PSQMW5MZ";
  if (choice?.analytics !== true || document.getElementById(id)) return;

  const browser = window as Window & { dataLayer?: unknown[] };
  const queue = (browser.dataLayer ??= []);
  const ads = choice.marketing === true ? "granted" : "denied";
  // Google consent commands use an Arguments object in the data layer.
  function gtag(..._args: unknown[]) {
    queue.push(arguments);
  }
  gtag("consent", "default", {
    analytics_storage: "granted",
    ad_storage: ads,
    ad_user_data: ads,
    ad_personalization: ads,
  });
  queue.push({ "gtm.start": Date.now(), event: "gtm.js" });
  const script = document.createElement("script");
  script.id = id;
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtm.js?id=${id}`;
  document.head.appendChild(script);
}

function saveChoice(choice: Omit<CookieChoice, "necessary" | "savedAt">) {
  const payload: CookieChoice = {
    necessary: true,
    analytics: choice.analytics,
    marketing: choice.marketing,
    savedAt: new Date().toISOString(),
  };
  localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  loadAnalytics(payload);
  window.dispatchEvent(new CustomEvent("ancap-cookie-consent", { detail: payload }));
}

export function CookieConsent() {
  const { t } = useLanguage();
  const [visible, setVisible] = React.useState(true);
  const [customizing, setCustomizing] = React.useState(false);
  const [analytics, setAnalytics] = React.useState(false);
  const [marketing, setMarketing] = React.useState(false);

  React.useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (!stored) delete document.documentElement.dataset.cookieChoice;
      setVisible(!stored);
      if (stored) loadAnalytics(JSON.parse(stored));
    } catch {
      // Optional processing stays disabled when storage is unavailable.
      setVisible(true);
    }
  }, []);

  const persist = (choice: { analytics: boolean; marketing: boolean }) => {
    try {
      saveChoice(choice);
    } catch {
      // Do not enable optional services without a persisted choice.
    } finally {
      setVisible(false);
    }
  };

  if (!visible) return null;

  return (
    <section
      data-cookie-banner=""
      aria-label={t("cookies.title")}
      className={`fixed inset-x-0 bottom-0 z-[120] ${customizing ? "max-h-[85dvh]" : "max-h-[42dvh]"} overflow-y-auto py-0 px-2 sm:max-h-[85dvh] pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:pl-4 sm:pr-24`}
    >
      <div className="mx-auto max-w-5xl rounded-2xl border border-white/12 bg-[#071020]/95 p-3 text-white shadow-[0_-18px_70px_rgba(0,0,0,0.46)] sm:backdrop-blur-xl sm:p-5">
        <div className="grid gap-2 sm:gap-4 lg:grid-cols-[1fr_auto] lg:items-end">
          <div className="min-w-0">
            <div className="mb-1 flex flex-wrap items-center gap-2">
              <span className="rounded-full border border-emerald-400/30 bg-emerald-400/10 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-emerald-200">
                {t("cookies.badge")}
              </span>
              <span className="text-sm font-semibold text-white">{t("cookies.title")}</span>
            </div>
            <p className="max-w-3xl text-[13px] leading-5 sm:text-sm sm:leading-6 text-white/72">{t("cookies.body")}</p>
            <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-white/70">
              <Link prefetch={false} className="hover:text-emerald-200" href="/legal">
                {t("legal.hubLink")}
              </Link>
              <Link prefetch={false} className="hover:text-emerald-200" href="/legal/cookies">
                {t("cookies.policy")}
              </Link>
              <Link prefetch={false} className="hover:text-emerald-200" href="/legal/privacy">
                {t("cookies.privacy")}
              </Link>
              <Link prefetch={false} className="hover:text-emerald-200" href="/legal/terms">
                {t("cookies.terms")}
              </Link>
              <Link prefetch={false} className="hover:text-emerald-200" href="/legal/risk">
                {t("legal.riskLink")}
              </Link>
            </div>

            {customizing && (
              <div className="mt-4 grid gap-2 rounded-xl border border-white/10 bg-white/[0.035] p-3 text-sm sm:grid-cols-2">
                <label className="flex items-start gap-3 rounded-lg px-1 py-1">
                  <input type="checkbox" checked readOnly className="mt-1 accent-emerald-400" />
                  <span>
                    <span className="block font-medium text-white/90">{t("cookies.necessary")}</span>
                    <span className="block text-xs leading-5 text-white/55">{t("cookies.necessaryHint")}</span>
                  </span>
                </label>
                <label className="flex items-start gap-3 rounded-lg px-1 py-1">
                  <input
                    type="checkbox"
                    checked={analytics}
                    onChange={(event) => setAnalytics(event.target.checked)}
                    className="mt-1 accent-emerald-400"
                  />
                  <span>
                    <span className="block font-medium text-white/90">{t("cookies.analytics")}</span>
                    <span className="block text-xs leading-5 text-white/55">{t("cookies.analyticsHint")}</span>
                  </span>
                </label>
                <label className="flex items-start gap-3 rounded-lg px-1 py-1 sm:col-span-2">
                  <input
                    type="checkbox"
                    checked={marketing}
                    onChange={(event) => setMarketing(event.target.checked)}
                    className="mt-1 accent-emerald-400"
                  />
                  <span>
                    <span className="block font-medium text-white/90">{t("cookies.marketing")}</span>
                    <span className="block text-xs leading-5 text-white/55">{t("cookies.marketingHint")}</span>
                  </span>
                </label>
              </div>
            )}
          </div>

          <div className="grid min-w-0 grid-cols-2 gap-2 sm:flex sm:flex-row lg:flex-col">
            {customizing ? (
              <button
                type="button"
                onClick={() => persist({ analytics, marketing })}
                className="min-h-11 rounded-full bg-emerald-400 px-2 py-2 text-[13px] sm:px-4 sm:text-sm font-semibold text-[#04160f] transition hover:bg-emerald-300"
              >
                {t("cookies.save")}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => persist({ analytics: true, marketing: true })}
                className="min-h-11 rounded-full bg-emerald-400 px-2 py-2 text-[13px] sm:px-4 sm:text-sm font-semibold text-[#04160f] transition hover:bg-emerald-300"
              >
                {t("cookies.acceptAll")}
              </button>
            )}
            <button
              type="button"
              onClick={() => persist({ analytics: false, marketing: false })}
              className="min-h-11 rounded-full border border-white/12 bg-white/[0.04] px-2 py-2 text-[13px] sm:px-4 sm:text-sm font-semibold text-white/84 transition hover:bg-white/[0.08]"
            >
              {t("cookies.necessaryOnly")}
            </button>
            {!customizing && (
              <button
                type="button"
                onClick={() => setCustomizing(true)}
                className="col-span-2 min-h-11 rounded-full border border-white/12 bg-transparent px-2 py-2 text-[13px] sm:px-4 sm:text-sm font-semibold text-white/68 transition hover:bg-white/[0.06] hover:text-white"
              >
                {t("cookies.customize")}
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
