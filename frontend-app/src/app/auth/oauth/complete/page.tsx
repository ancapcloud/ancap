"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Navigation } from "@/components/Navigation";
import { auth, users } from "@/lib/api";
import { safeAuthReturn } from "@/lib/authReturn";
import { safeSetItem } from "@/lib/safeStorage";

function OAuthCompleteInner() {
  const searchParams = useSearchParams();
  const nextHref = useMemo(() => safeAuthReturn(searchParams?.get("next")), [searchParams]);
  const ticket = searchParams?.get("ticket") || "";
  const [error, setError] = useState("");
  const [walletMnemonic, setWalletMnemonic] = useState("");

  const finish = (href: string) => {
    window.location.replace(href);
  };

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const me = await users.me();
        if (cancelled) return;
        safeSetItem("ancap_user", JSON.stringify(me));
        if (!ticket) {
          finish(nextHref);
          return;
        }
        const revealed = await auth.oauthWalletReveal(ticket);
        if (cancelled) return;
        const mnemonic = String(revealed?.wallet_backup_mnemonic || "");
        if (mnemonic) {
          setWalletMnemonic(mnemonic);
        } else {
          finish(nextHref);
        }
      } catch (err: unknown) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not finish social sign-in");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [nextHref, ticket]);

  return (
    <>
      <div className="relative z-10 flex min-h-[calc(100vh-80px)] items-center justify-center" style={{ padding: "24px" }}>
        <div className="card" style={{ maxWidth: "420px", width: "100%", textAlign: "center" }}>
          <h1 style={{ fontSize: "1.25rem", fontWeight: 600, color: "var(--text)" }}>Finishing sign-in</h1>
          {error ? (
            <p style={{ color: "#ef4444", marginTop: "12px" }}>{error}</p>
          ) : (
            <p style={{ color: "var(--text-muted)", marginTop: "12px" }}>Please wait while ANCAP opens your account.</p>
          )}
        </div>
      </div>

      {walletMnemonic && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.65)",
            display: "grid",
            placeItems: "center",
            zIndex: 200,
            padding: "16px",
          }}
        >
          <div className="card" style={{ maxWidth: "760px", width: "100%" }}>
            <h2 style={{ marginTop: 0, marginBottom: "10px", fontSize: "1.25rem", fontWeight: 700 }}>
              Save your ACP wallet seed phrase
            </h2>
            <p style={{ marginTop: 0, color: "var(--text-muted)", lineHeight: 1.6 }}>
              This phrase is shown only once. Write it down offline. If you lose it, wallet recovery is impossible.
            </p>
            <div
              style={{
                marginTop: "12px",
                border: "1px solid var(--border)",
                borderRadius: "10px",
                padding: "14px",
                background: "var(--bg)",
                fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
                lineHeight: 1.8,
                wordBreak: "break-word",
              }}
            >
              {walletMnemonic}
            </div>
            <div style={{ display: "flex", gap: "10px", marginTop: "14px", justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-ghost" onClick={() => navigator.clipboard?.writeText(walletMnemonic)}>
                Copy phrase
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setWalletMnemonic("");
                  finish(nextHref);
                }}
              >
                I saved it
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export default function OAuthCompletePage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <Navigation />
      <Suspense fallback={<div className="min-h-screen bg-[var(--bg)]" aria-hidden />}>
        <OAuthCompleteInner />
      </Suspense>
    </div>
  );
}
