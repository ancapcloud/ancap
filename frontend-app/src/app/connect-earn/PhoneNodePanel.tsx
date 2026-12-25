"use client";

import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch, getApiUrl } from "@/lib/api";
import {
  PHONE_HEARTBEAT_MS,
  clearStoredPhoneNode,
  detectPhonePlatform,
  phoneHeartbeatMetrics,
  readStoredPhoneNode,
  writeStoredPhoneNode,
  type PhonePlatform,
} from "@/lib/phoneNode";
import { connectEarnByLang } from "@/locales/connectEarn";

type PhoneOwner = {
  consent_accepted: boolean;
  nodes: Array<{
    id: string;
    name: string;
    platform: string;
    paused: boolean;
    online: boolean;
    earned_acp: string | number;
  }>;
};

async function sendHeartbeat(id: string, token: string) {
  try {
    const response = await fetch(`${getApiUrl()}/compute/nodes/${id}/heartbeat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Node-Token": token,
      },
      credentials: "include",
      body: JSON.stringify(phoneHeartbeatMetrics()),
    });
    if (response.status === 403) {
      clearStoredPhoneNode();
    }
    return response.ok;
  } catch {
    return false;
  }
}

export function PhoneNodePanel({
  consentAccepted,
  refreshKey,
  onChanged,
}: {
  consentAccepted: boolean;
  refreshKey: number;
  onChanged: () => void;
}) {
  const { lang } = useLanguage();
  const text = connectEarnByLang[lang];
  const { isAuthenticated } = useAuth();
  const [platform, setPlatform] = useState<PhonePlatform | null>(null);
  const [owner, setOwner] = useState<PhoneOwner | null>(null);
  const [joinedHere, setJoinedHere] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const onChangedRef = useRef(onChanged);
  onChangedRef.current = onChanged;
  const consented = Boolean(consentAccepted || owner?.consent_accepted);

  useEffect(() => {
    setPlatform(detectPhonePlatform(navigator.userAgent));
    setJoinedHere(Boolean(readStoredPhoneNode()));
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      setOwner(null);
      return;
    }
    const controller = new AbortController();
    apiFetch("/phone-node/me", { cache: "no-store", signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setOwner(data);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Failed to load");
        }
      });
    return () => controller.abort();
  }, [isAuthenticated, consentAccepted, refreshKey]);

  useEffect(() => {
    if (!isAuthenticated) return;
    const stored = readStoredPhoneNode();
    if (!stored) return;
    let cancelled = false;
    const beat = async () => {
      if (cancelled || document.visibilityState === "hidden") return;
      await sendHeartbeat(stored.id, stored.token);
      onChangedRef.current();
    };
    void beat();
    const timer = window.setInterval(() => void beat(), PHONE_HEARTBEAT_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") void beat();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [isAuthenticated, joinedHere]);

  async function joinPhone() {
    if (!platform || !consented || busy) return;
    setBusy(true);
    setError("");
    try {
      const created = await apiFetch("/phone-node/join", {
        method: "POST",
        body: JSON.stringify({
          name: platform === "ios" ? "iPhone" : "Android phone",
          platform,
        }),
      });
      writeStoredPhoneNode({
        id: created.id,
        token: created.token,
        platform,
      });
      setJoinedHere(true);
      await sendHeartbeat(created.id, created.token);
      const next = await apiFetch("/phone-node/me", { cache: "no-store" });
      setOwner(next);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Join failed");
    } finally {
      setBusy(false);
    }
  }

  if (!isAuthenticated) return null;

  const local = owner?.nodes?.find((node) => node.id === readStoredPhoneNode()?.id);

  return (
    <section className="mt-8 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
      <h2 className="text-xl font-semibold">{text.phoneTitle}</h2>
      <p className="mt-2 text-sm leading-7 text-white/72">{text.phoneLead}</p>
      <p className="mt-2 text-sm leading-7 text-white/72">{text.phoneNeedConsent}</p>
      <p className="mt-2 text-sm leading-7 text-white/72">{text.phoneNoDesktopCommand}</p>
      <p className="mt-2 text-sm leading-7 text-white/72">{text.phoneKeepOpen}</p>
      <p className="mt-2 text-sm leading-7 text-white/72">{text.phoneNoLocalModel}</p>
      <p className="mt-2 text-sm leading-7 text-white/72">{text.phoneTokenHidden}</p>
      {!platform ? (
        <p className="mt-3 text-sm text-white/65">{text.phoneOpenOnPhone}</p>
      ) : (
        <button
          type="button"
          className="mt-4 rounded-full bg-emerald-400 px-5 py-2.5 text-sm font-semibold text-slate-950 disabled:opacity-50"
          disabled={!consented || busy || joinedHere}
          onClick={() => void joinPhone()}
        >
          {joinedHere ? text.phoneJoined : text.phoneJoin}
        </button>
      )}
      {local ? (
        <p className="mt-3 text-sm">
          {local.name} · {local.paused ? text.paused : local.online ? text.online : text.offline}
        </p>
      ) : null}
      {error ? <p className="mt-3 text-sm text-amber-200">{error}</p> : null}
    </section>
  );
}
