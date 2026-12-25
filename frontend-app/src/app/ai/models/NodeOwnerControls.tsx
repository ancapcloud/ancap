"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { NodeConsent } from "./NodeConsent";
import { NodeModelClassConsent } from "./NodeModelClassConsent";

export type OwnerNode = {
  id: string;
  name: string;
  enabled: boolean;
  paused?: boolean;
  online?: boolean;
  dropped?: boolean;
  ceiling_cpu_percent?: number;
  ceiling_ram_spare_mb?: number;
  ceiling_jobs_per_day?: number | null;
  ceiling_jobs_remaining?: number | null;
  ceiling_hour_start?: number | null;
  ceiling_hour_end?: number | null;
};

const copy = {
  en: {
    safety:
      "The node talks only to ANCAP. It does not copy itself, scan the local network, or change the owner system.",
    join: "Join",
    name: "Node name",
    register: "Register node",
    pause: "Pause",
    resume: "Resume",
    paused: "Paused. New jobs do not arrive.",
    continues: "The system continues on the remaining nodes.",
    ceiling: "Capacity ceiling",
    cpu: "Max CPU load ANCAP may use (%)",
    ram: "RAM left for the owner (MiB)",
    jobs: "Jobs per day (optional)",
    hours: "UTC hours (optional, start and end)",
    save: "Save ceiling",
    leave: "Leave",
    leaveConfirm: "Leave the system and revoke this node?",
    remaining: "Jobs remaining today",
    busy: "A busy owner machine is not taken.",
    tokenHidden: "The node token stays only on this computer and is not shown here. Use the one-command install on Computer help.",
    helpLink: "Computer help",
  },
  ru: {
    safety:
      "Узел говорит только с ANCAP. Он не копирует себя, не сканирует локальную сеть и не меняет систему владельца.",
    join: "Вступление",
    name: "Название узла",
    register: "Зарегистрировать узел",
    pause: "Пауза",
    resume: "Снять паузу",
    paused: "Пауза. Новые задания не приходят.",
    continues: "Система продолжает работу на оставшихся узлах.",
    ceiling: "Потолок мощности",
    cpu: "Максимальная загрузка CPU, которую может взять ANCAP (%)",
    ram: "Память, которую оставить владельцу (МиБ)",
    jobs: "Заданий в сутки (необязательно)",
    hours: "Часы UTC (необязательно, начало и конец)",
    save: "Сохранить потолок",
    leave: "Выйти",
    leaveConfirm: "Выйти из системы и отозвать этот узел?",
    remaining: "Осталось заданий сегодня",
    busy: "Занятую машину владельца система не берёт.",
    tokenHidden: "Токен узла остаётся только на этом компьютере и здесь не показывается. Используйте установку одной командой на странице помощи с компьютером.",
    helpLink: "Помощь с компьютером",
  },
  uk: {
    safety:
      "Вузол говорить лише з ANCAP. Він не копіює себе, не сканує локальну мережу і не змінює систему власника.",
    join: "Вступ",
    name: "Назва вузла",
    register: "Зареєструвати вузол",
    pause: "Пауза",
    resume: "Зняти паузу",
    paused: "Пауза. Нові завдання не надходять.",
    continues: "Система продовжує роботу на решті вузлів.",
    ceiling: "Стеля потужності",
    cpu: "Максимальне навантаження CPU, яке може взяти ANCAP (%)",
    ram: "Пам’ять, яку лишити власнику (МіБ)",
    jobs: "Завдань на добу (необов’язково)",
    hours: "Години UTC (необов’язково, початок і кінець)",
    save: "Зберегти стелю",
    leave: "Вийти",
    leaveConfirm: "Вийти із системи і відкликати цей вузол?",
    remaining: "Залишилось завдань сьогодні",
    busy: "Зайняту машину власника система не бере.",
    tokenHidden: "Токен вузла лишається лише на цьому комп’ютері і тут не показується. Скористайтеся встановленням однією командою на сторінці допомоги з комп’ютером.",
    helpLink: "Допомога з комп’ютером",
  },
  de: {
    safety:
      "Der Knoten spricht nur mit ANCAP. Er kopiert sich nicht, scannt nicht das lokale Netz und ändert nicht das System des Eigentümers.",
    join: "Beitritt",
    name: "Knotenname",
    register: "Knoten registrieren",
    pause: "Pause",
    resume: "Fortsetzen",
    paused: "Pausiert. Neue Aufträge kommen nicht.",
    continues: "Das System arbeitet auf den übrigen Knoten weiter.",
    ceiling: "Kapazitätsgrenze",
    cpu: "Maximale CPU-Last, die ANCAP nutzen darf (%)",
    ram: "RAM für den Eigentümer belassen (MiB)",
    jobs: "Aufträge pro Tag (optional)",
    hours: "UTC-Stunden (optional, Start und Ende)",
    save: "Grenze speichern",
    leave: "Austreten",
    leaveConfirm: "System verlassen und diesen Knoten widerrufen?",
    remaining: "Heute verbleibende Aufträge",
    busy: "Ein beschäftigter Rechner des Eigentümers wird nicht genommen.",
    tokenHidden: "Das Knotentoken bleibt nur auf diesem Computer und wird hier nicht gezeigt. Nutzen Sie die Installation mit einem Befehl unter Computerhilfe.",
    helpLink: "Computerhilfe",
  },
  "zh-Hant": {
    safety:
      "節點只與 ANCAP 通訊。它不會自我複製、掃描區域網路，也不會更改擁有者的系統。",
    join: "加入",
    name: "節點名稱",
    register: "註冊節點",
    pause: "暫停",
    resume: "恢復",
    paused: "已暫停。不會收到新任務。",
    continues: "系統會在其餘節點上繼續工作。",
    ceiling: "容量上限",
    cpu: "ANCAP 可使用的最高 CPU 負載 (%)",
    ram: "留給擁有者的記憶體 (MiB)",
    jobs: "每日任務數（可選）",
    hours: "UTC 時段（可選，開始與結束）",
    save: "儲存上限",
    leave: "退出",
    leaveConfirm: "退出系統並撤銷此節點？",
    remaining: "今日剩餘任務",
    busy: "擁有者忙碌中的機器不會被取用。",
    tokenHidden: "節點權杖只留在這台電腦上，此處不顯示。請使用電腦協助頁的一鍵安裝指令。",
    helpLink: "電腦協助",
  },
} as const;

const button =
  "rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold disabled:opacity-50";

export function NodeSafetyNote() {
  const { lang } = useLanguage();
  const t = copy[lang];
  return (
    <p className="my-3 text-sm text-[var(--text-muted)]">
      {t.safety} {t.busy}
    </p>
  );
}

export function NodeControls({
  node,
  onChanged,
}: {
  node: OwnerNode;
  onChanged?: () => void;
}) {
  const { lang } = useLanguage();
  const t = copy[lang];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  if (!node.enabled) return null;

  async function send(body?: object, leave = false) {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      if (leave) {
        await apiFetch(`/compute/nodes/${node.id}`, { method: "DELETE" });
      } else {
        await apiFetch(`/compute/nodes/${node.id}/controls`, {
          method: "POST",
          body: JSON.stringify(body),
        });
      }
      onChanged?.();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  function saveCeiling(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const jobs = String(form.get("jobs") || "").trim();
    const start = String(form.get("hour_start") || "").trim();
    const end = String(form.get("hour_end") || "").trim();
    const body: Record<string, unknown> = {
      ceiling_cpu_percent: Number(form.get("cpu")),
      ceiling_ram_spare_mb: Number(form.get("ram")),
    };
    if (jobs) body.ceiling_jobs_per_day = Number(jobs);
    else body.clear_jobs_ceiling = true;
    if (start && end) {
      body.ceiling_hour_start = Number(start);
      body.ceiling_hour_end = Number(end);
    } else body.clear_hours = true;
    void send(body);
  }

  return (
    <div className="mt-3 grid gap-2 text-sm">
      {node.paused ? <p role="status">{t.paused}</p> : null}
      {node.paused || node.dropped ? <p role="status">{t.continues}</p> : null}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={button}
          disabled={busy}
          onClick={() => void send({ paused: !node.paused })}
        >
          {node.paused ? t.resume : t.pause}
        </button>
        <button
          type="button"
          className={button}
          disabled={busy}
          onClick={() => {
            if (window.confirm(t.leaveConfirm)) void send(undefined, true);
          }}
        >
          {t.leave}
        </button>
      </div>
      <form className="grid gap-2 rounded-xl border border-[var(--border)] p-3" onSubmit={saveCeiling}>
        <strong>{t.ceiling}</strong>
        <label>
          {t.cpu}{" "}
          <input
            className="w-20 rounded border bg-transparent p-1"
            name="cpu"
            type="number"
            min={1}
            max={90}
            defaultValue={node.ceiling_cpu_percent ?? 90}
            required
          />
        </label>
        <label>
          {t.ram}{" "}
          <input
            className="w-24 rounded border bg-transparent p-1"
            name="ram"
            type="number"
            min={128}
            defaultValue={node.ceiling_ram_spare_mb ?? 128}
            required
          />
        </label>
        <label>
          {t.jobs}{" "}
          <input
            className="w-20 rounded border bg-transparent p-1"
            name="jobs"
            type="number"
            min={1}
            max={50}
            defaultValue={node.ceiling_jobs_per_day ?? ""}
          />
        </label>
        <label>
          {t.hours}{" "}
          <input
            className="w-16 rounded border bg-transparent p-1"
            name="hour_start"
            type="number"
            min={0}
            max={23}
            defaultValue={node.ceiling_hour_start ?? ""}
          />
          {" – "}
          <input
            className="w-16 rounded border bg-transparent p-1"
            name="hour_end"
            type="number"
            min={0}
            max={23}
            defaultValue={node.ceiling_hour_end ?? ""}
          />
        </label>
        {node.ceiling_jobs_remaining != null ? (
          <p>
            {t.remaining} · {node.ceiling_jobs_remaining}
          </p>
        ) : null}
        <button className={button} disabled={busy}>
          {t.save}
        </button>
      </form>
      {error ? <p role="alert">{t.save}</p> : null}
    </div>
  );
}

export function NodeJoinPanel() {
  const { lang } = useLanguage();
  const { isAuthenticated } = useAuth();
  const t = copy[lang];
  const [consent, setConsent] = useState(false);
  const [rows, setRows] = useState<OwnerNode[]>([]);
  const [registered, setRegistered] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!isAuthenticated) {
      setRows([]);
      return;
    }
    const controller = new AbortController();
    apiFetch("/compute/nodes", { cache: "no-store", signal: controller.signal })
      .then((list) => {
        if (!controller.signal.aborted && Array.isArray(list)) setRows(list);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [isAuthenticated, version]);

  async function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = String(new FormData(event.currentTarget).get("name") || "").trim();
    if (!name || !consent || busy) return;
    setBusy(true);
    setError(false);
    try {
      await apiFetch("/compute/nodes", {
        method: "POST",
        body: JSON.stringify({ name }),
      });
      setRegistered(true);
      setVersion((n) => n + 1);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  if (!isAuthenticated) return <NodeSafetyNote />;

  return (
    <section className="my-4 grid gap-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 text-sm">
      <h3 className="text-base font-semibold">{t.join}</h3>
      <NodeSafetyNote />
      <NodeConsent onAccepted={setConsent} />
      <form className="flex flex-wrap gap-2" onSubmit={(event) => void register(event)}>
        <input
          className="min-w-0 rounded-xl border border-[var(--border)] bg-[var(--card)] px-3 py-2"
          name="name"
          required
          maxLength={64}
          aria-label={t.name}
          placeholder={t.name}
        />
        <button className={button} disabled={busy || registered || !consent}>
          {t.register}
        </button>
      </form>
      {registered ? (
        <p className="rounded-xl bg-[var(--card)] p-3">
          {t.tokenHidden}{" "}
          <Link href="/computer-help" className="underline">{t.helpLink}</Link>
        </p>
      ) : null}
      {rows.map((node) => (
        <div key={node.id} className="rounded-xl border border-[var(--border)] p-3">
          <strong>{node.name}</strong>
          {node.paused ? <span> · {t.pause}</span> : null}
          <NodeControls node={node} onChanged={() => setVersion((n) => n + 1)} />
          {node.enabled ? (
            <NodeModelClassConsent
              nodeId={node.id}
              onChanged={() => setVersion((n) => n + 1)}
            />
          ) : null}
        </div>
      ))}
      {error ? <p role="alert">{t.register}</p> : null}
    </section>
  );
}
