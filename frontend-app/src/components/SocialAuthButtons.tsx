"use client";

import { useEffect, useState } from "react";
import { auth } from "@/lib/api";
import { useLanguage } from "@/components/LanguageProvider";

export function SocialAuthButtons({
  nextHref,
  referralCode,
  disabled,
  disabledReason,
}: {
  nextHref: string;
  referralCode?: string;
  disabled?: boolean;
  disabledReason?: string;
}) {
  const { t } = useLanguage();
  const [googleConfigured, setGoogleConfigured] = useState<boolean | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    auth
      .oauthProviders()
      .then((data) => {
        if (cancelled) return;
        setGoogleConfigured(Boolean(data?.google?.configured));
      })
      .catch(() => {
        if (!cancelled) {
          setGoogleConfigured(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const startGoogle = () => {
    setError("");
    if (disabled) {
      setError(disabledReason || t("auth.oauthAcceptLegal"));
      return;
    }
    if (googleConfigured === false) {
      setError(t("auth.googleNotConfigured"));
      return;
    }
    window.location.href = auth.oauthStartUrl("google", nextHref, referralCode);
  };

  return (
    <div style={{ marginBottom: "20px" }}>
      <div style={{ display: "grid", gap: "10px" }}>
        <button
          type="button"
          className="btn btn-ghost"
          style={{ width: "100%" }}
          onClick={startGoogle}
        >
          {t("auth.continueWithGoogle")}
        </button>
      </div>
      <p style={{ margin: "10px 0 0", fontSize: "0.8rem", lineHeight: 1.5, color: "var(--text-muted)", textAlign: "center" }}>
        {t("auth.oauthLegalNote")}
      </p>
      {error && (
        <div
          style={{
            marginTop: "12px",
            padding: "12px",
            borderRadius: "8px",
            background: "rgba(239, 68, 68, 0.1)",
            color: "#ef4444",
            fontSize: "0.9rem",
          }}
        >
          {error}
        </div>
      )}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "10px",
          marginTop: "16px",
          color: "var(--text-muted)",
          fontSize: "0.8rem",
        }}
      >
        <div style={{ flex: 1, height: 1, background: "var(--border)" }} />
        <span>{t("auth.walletOr")}</span>
        <div style={{ flex: 1, height: 1, background: "var(--border)" }} />
      </div>
    </div>
  );
}
