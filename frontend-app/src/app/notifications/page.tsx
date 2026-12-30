"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Navigation } from "@/components/Navigation";
import { useAuth } from "@/components/AuthProvider";
import { growthNotifications } from "@/lib/api";
import Link from "next/link";
import { useLanguage } from "@/components/LanguageProvider";
import { paid } from "../ai/models/paid";
import { orderLink } from "../ai/models/orderLink";

type Notification = {
  id: string;
  type: string;
  priority: string;
  payload: any;
  is_read: boolean;
  created_at: string;
  read_at?: string | null;
};

export default function NotificationsPage() {
  const { user, isAuthenticated, isLoading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!isLoading && !isAuthenticated) router.push("/login");
  }, [isAuthenticated, isLoading, router]);
  // Old notifications must not survive a change of signed-in account.
  return <div className="page">
    <Navigation />
    {!isLoading && isAuthenticated && user?.id && <PrivateNotifications key={user.id}/>}
  </div>;
}

function PrivateNotifications() {
  const { lang } = useLanguage();
  const t = paid[lang];
  const orderLabels: Record<string, string> = {
    ai_order_review: t.review,
    ai_order_paid: t.paid,
    ai_order_disputed: t.disputed,
    ai_order_refunded: t.refunded,
  };
  const [items, setItems] = useState<Notification[]>([]);
  const [error, setError] = useState<string>("");

  async function refresh() {
    try {
      setError("");
      const r = await growthNotifications.list(200);
      setItems(r || []);
    } catch (e: any) {
      setError(e.message || "Failed to load notifications");
    }
  }

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function markRead(id: string) {
    try {
      await growthNotifications.markRead(id);
      await refresh();
    } catch (e: any) {
      setError(e.message || "Failed to mark read");
    }
  }

  return (
    <main className="container" style={{ paddingTop: 24, paddingBottom: 24 }}>
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <h1 style={{ marginTop: 0 }}>Notifications</h1>
            <button className="btn btn-ghost" onClick={refresh}>Refresh</button>
          </div>
          {error && <div className="alert alert-error">{error}</div>}
          <div style={{ display: "grid", gap: 10 }}>
            {items.map((n) => (
              <div key={n.id} className="card" style={{ padding: 12, opacity: n.is_read ? 0.7 : 1 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                  <div style={{ fontWeight: 700 }}>{Object.hasOwn(orderLabels, n.type) ? orderLabels[n.type] : n.type}</div>
                  <div style={{ color: "var(--text-muted)", fontSize: 12 }}>
                    {new Date(n.created_at).toLocaleString()} · {n.priority}
                  </div>
                </div>
                {Object.hasOwn(orderLabels, n.type) ? <div className="my-2 break-all">
                  <Link className="underline" href={orderLink(n.payload?.quote_id)} prefetch={false}>{t.open} · {String(n.payload?.quote_id ?? "")}</Link>
                </div> : <pre style={{ marginTop: 8, fontSize: 12, overflowX: "auto" }}>
                  {JSON.stringify(n.payload || {}, null, 2)}
                </pre>}
                {!n.is_read && (
                  <button className="btn btn-primary" onClick={() => markRead(n.id)} style={{ marginTop: 8 }}>
                    Mark read
                  </button>
                )}
              </div>
            ))}
            {items.length === 0 && !error && <div style={{ color: "var(--text-muted)" }}>No notifications.</div>}
          </div>
        </div>
    </main>
  );
}

