"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";

type PendingLoad = {
  id: string;
  source: string;
  model: string;
  status: string;
  model_class?: string | null;
  checks_passed?: boolean;
  detail?: string | null;
};

type CheckRow = {
  id: string;
  source: string;
  model: string;
  model_class: string;
  passed: boolean;
  source_ok: boolean;
  license_ok: boolean;
  safety_ok: boolean;
  license?: string | null;
  detail?: string | null;
};

type Intake = {
  pending?: PendingLoad[];
  checks?: CheckRow[];
};

const copy = {
  en: {
    title: "Internet model consent",
    lead: "A new model is not downloaded or run on this node until source, license, and safety checks pass and you opt in. You can refuse.",
    accept: "Allow this model class on this node",
    refuse: "Refuse",
    passed: "Checks passed",
    failed: "Failed check. This model is not the live model.",
    waiting: "Waiting for your consent.",
    empty: "No pending model-class request.",
    governed: "Learning stays under coordinator governance. The node talks only to ANCAP.",
  },
  ru: {
    title: "Согласие на класс модели",
    lead: "Новая модель не скачивается и не запускается на этом узле, пока не пройдут проверки источника, лицензии и безопасности и пока вы явно не согласитесь. Можно отказать.",
    accept: "Разрешить этот класс модели на этом узле",
    refuse: "Отказать",
    passed: "Проверки пройдены",
    failed: "Проверка не прошла. Эта модель не становится рабочей.",
    waiting: "Нужно ваше согласие.",
    empty: "Нет запроса согласия на класс модели.",
    governed: "Обучение остаётся под управлением координатора. Узел говорит только с ANCAP.",
  },
  uk: {
    title: "Згода на клас моделі",
    lead: "Нова модель не завантажується і не запускається на цьому вузлі, доки не пройдуть перевірки джерела, ліцензії та безпеки і доки ви явно не погодитеся. Можна відмовити.",
    accept: "Дозволити цей клас моделі на цьому вузлі",
    refuse: "Відмовити",
    passed: "Перевірки пройдено",
    failed: "Перевірка не пройшла. Ця модель не стає робочою.",
    waiting: "Потрібна ваша згода.",
    empty: "Немає запиту згоди на клас моделі.",
    governed: "Навчання лишається під керуванням координатора. Вузол говорить лише з ANCAP.",
  },
  de: {
    title: "Zustimmung zur Modellklasse",
    lead: "Ein neues Modell wird auf diesem Knoten erst heruntergeladen oder ausgeführt, wenn Quellen-, Lizenz- und Sicherheitsprüfung bestanden sind und Sie zustimmen. Sie können ablehnen.",
    accept: "Diese Modellklasse auf diesem Knoten erlauben",
    refuse: "Ablehnen",
    passed: "Prüfungen bestanden",
    failed: "Prüfung fehlgeschlagen. Dieses Modell wird nicht das Live-Modell.",
    waiting: "Ihre Zustimmung ist erforderlich.",
    empty: "Keine offene Anfrage zur Modellklasse.",
    governed: "Das Lernen bleibt unter Kontrolle des Koordinators. Der Knoten spricht nur mit ANCAP.",
  },
  "zh-Hant": {
    title: "模型類別同意",
    lead: "新模型在來源、授權與安全檢查通過且您明確同意之前，不會下載或在此節點執行。您可以拒絕。",
    accept: "允許此模型類別用於此節點",
    refuse: "拒絕",
    passed: "檢查已通過",
    failed: "檢查未通過。此模型不會成為線上模型。",
    waiting: "需要您的同意。",
    empty: "目前沒有模型類別同意請求。",
    governed: "學習仍由協調器管控。節點只與 ANCAP 通訊。",
  },
} as const;

const button =
  "rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold disabled:opacity-50";

export function NodeModelClassConsent({
  nodeId,
  onChanged,
}: {
  nodeId: string;
  onChanged?: () => void;
}) {
  const { lang } = useLanguage();
  const { isAuthenticated } = useAuth();
  const t = copy[lang];
  const [intake, setIntake] = useState<Intake | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!isAuthenticated || !nodeId) {
      setIntake(null);
      return;
    }
    const controller = new AbortController();
    apiFetch("/compute/nodes/" + nodeId + "/model-intake", {
      cache: "no-store",
      signal: controller.signal,
    })
      .then((payload: Intake) => {
        if (!controller.signal.aborted) setIntake(payload);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [isAuthenticated, nodeId, version]);

  async function decide(row: PendingLoad, accepted: boolean) {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      await apiFetch("/compute/nodes/" + nodeId + "/model-class-consent", {
        method: "POST",
        body: JSON.stringify({
          source: row.source,
          model: row.model,
          model_class: row.model_class || row.source,
          accepted,
        }),
      });
      setVersion((n) => n + 1);
      onChanged?.();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  const pending = intake?.pending || [];
  const failed = (intake?.checks || []).filter((row) => !row.passed).slice(0, 3);

  return (
    <section className="my-3 grid gap-2 rounded-xl border border-[var(--border)] p-3 text-sm">
      <h4 className="font-semibold">{t.title}</h4>
      <p className="text-[var(--text-muted)]">{t.lead}</p>
      <p className="text-[var(--text-muted)]">{t.governed}</p>
      {pending.length ? (
        pending.map((row) => (
          <div key={row.id} className="grid gap-2 rounded-lg bg-[var(--bg)] p-2">
            <p>
              {row.model} · {row.model_class || row.source} · {t.waiting}
            </p>
            <p>{row.checks_passed ? t.passed : t.failed}</p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className={button}
                disabled={busy || !row.checks_passed}
                onClick={() => void decide(row, true)}
              >
                {t.accept}
              </button>
              <button
                type="button"
                className={button}
                disabled={busy}
                onClick={() => void decide(row, false)}
              >
                {t.refuse}
              </button>
            </div>
          </div>
        ))
      ) : (
        <p>{t.empty}</p>
      )}
      {failed.map((row) => (
        <p key={row.id} role="status">
          {row.model} · {t.failed}
          {row.detail ? " · " + row.detail : ""}
        </p>
      ))}
      {error ? <p role="alert">{t.refuse}</p> : null}
    </section>
  );
}
