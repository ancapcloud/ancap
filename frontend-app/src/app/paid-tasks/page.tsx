"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Navigation } from "@/components/Navigation";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch, getApiUrl } from "@/lib/api";
import s from "./paid-tasks.module.css";

type Category = "translation" | "labeling" | "photo" | "inventory";
type Tr = (ru: string, en: string) => string;
type Loc = { latitude: number; longitude: number };
type Terms = {
  title: string;
  description: string;
  criteria: string[];
  source_language?: string;
  target_language?: string;
  source_text?: string;
  glossary?: Record<string, string>;
  items?: string[];
  labels?: string[];
  city?: string;
  district?: string;
  address?: string;
  risks?: string;
};
type Task = {
  id: string;
  category: Category;
  status: string;
  role: "buyer" | "worker" | "operator";
  price_eur: string;
  gross_acp: string;
  fee_acp: string;
  payout_acp: string;
  assignment_id: string | null;
  deadline: string;
  due_at: string | null;
  revisions: number;
  terms: Terms;
  result: null | {
    translation?: string;
    labels?: string[];
    counts?: number[];
    notes?: string;
    staff_confirmation?: string;
  };
  verification: null | { decision: string; reason: string };
  photos: { id: string; available: boolean }[];
  events: { action: string; actor: string; detail: string; created_at: string }[];
};
type Profile = {
  user_id?: string;
  categories: Category[];
  languages: string[];
  city: string;
  min_payout_acp: string;
  worker_type: "human" | "agent";
  available: boolean;
  consent: boolean;
  adult_declared: boolean;
  adult_verified?: boolean;
};
type Status = {
  enabled: boolean;
  admitted?: boolean;
  admin?: boolean;
  user_id?: string;
  paused?: boolean;
};

const categories: Category[] = ["translation", "labeling", "photo", "inventory"];
const physical = (c: Category) => c === "photo" || c === "inventory";
const lines = (v: string) => v.split("\n").map((x) => x.trim()).filter(Boolean);

function categoryName(c: Category, t: Tr) {
  return {
    translation: t("Перевод", "Translation"),
    labeling: t("Разметка текста", "Text labeling"),
    photo: t("Фотофиксация объекта", "Photo documentation"),
    inventory: t("Инвентаризация", "Inventory check"),
  }[c];
}

function statusName(status: string, t: Tr) {
  const names: Record<string, [string, string]> = {
    pending_review: ["Ожидает проверки оператором", "Awaiting operator screening"],
    draft: ["Черновик — ожидает оплаты", "Draft — awaiting funding"],
    rejected: ["Отклонено", "Rejected"],
    open: ["Поиск исполнителя", "Finding a worker"],
    offered: ["Предложено исполнителю", "Offered to a worker"],
    accepted: ["Принято исполнителем", "Accepted by worker"],
    in_progress: ["Выполняется", "In progress"],
    revision: ["Требуется доработка", "Revision required"],
    review: ["Ожидает приёмки", "Awaiting acceptance"],
    manual_review: ["Проверяет оператор", "Operator review"],
    disputed: ["Спор", "Disputed"],
    incident: ["Остановлено по безопасности", "Stopped for safety"],
    paid: ["Оплачено исполнителю", "Paid to worker"],
    refunded: ["Средства возвращены", "Refunded"],
    cancelled: ["Отменено", "Cancelled"],
  };
  return names[status] ? t(...names[status]) : status;
}

function message(e: unknown) {
  return e instanceof Error ? e.message : String(e);
}

function post<T = unknown>(path: string, body: unknown = {}, method = "POST"): Promise<T> {
  return apiFetch(`/paid-tasks${path}`, { method, body: JSON.stringify(body) });
}

function Safety({ t }: { t: Tr }) {
  return (
    <details style={{ margin: "14px 0" }}>
      <summary>{t("Правила безопасности физической работы", "Physical work safety rules")}</summary>
      <ul className={s.muted}>
        <li>{t("Работают только совершеннолетние, лично, днём и с земли.", "Only adults may work, in person, during daylight and at ground level.")}</li>
        <li>{t("Не входите в жильё, не снимайте людей, документы и автомобильные номера.", "Do not enter homes or photograph people, documents, or vehicle license plates.")}</li>
        <li>{t("Не перемещайте предметы и не передавайте ключи, пароли или деньги.", "Do not move objects or share keys, passwords, or money.")}</li>
        <li>{t("При опасности остановите работу. В экстренной ситуации звоните 112.", "Stop if there is danger. In an emergency, call 112.")}</li>
        <li>{t("Заказчик отвечает за разрешение на доступ и безопасность места. Исполнитель отвечает за выполнение согласованной работы и достоверность отчёта.", "The customer is responsible for permission to access the site and its safety. The worker is responsible for performing the agreed work and reporting accurately.")}</li>
      </ul>
    </details>
  );
}

export default function PaidTasksPage() {
  const { lang } = useLanguage();
  const t: Tr = (ru, en) => (lang === "ru" ? ru : en);
  const { isAuthenticated, isLoading } = useAuth();
  const [status, setStatus] = useState<Status | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [queue, setQueue] = useState<Task[]>([]);
  const [workers, setWorkers] = useState<Profile[]>([]);
  const [selected, setSelected] = useState<Task | null>(null);
  const [tab, setTab] = useState<"tasks" | "create" | "worker" | "operator">("tasks");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (preferred?: string | null) => {
    const st: Status = await apiFetch("/paid-tasks/status", { cache: "no-store" });
    setStatus(st);
    if (!st.enabled || !isAuthenticated) {
      setTasks([]);
      setSelected(null);
      return;
    }
    const list: Task[] = await apiFetch("/paid-tasks", { cache: "no-store" });
    setTasks(list);
    if (st.admin) {
      const op = await apiFetch("/paid-tasks/operator", { cache: "no-store" });
      setQueue(op.tasks);
      setWorkers(op.workers);
    }
    const id = preferred === undefined ? new URLSearchParams(window.location.search).get("task") : preferred;
    if (id) {
      try {
        setSelected(await apiFetch(`/paid-tasks/${encodeURIComponent(id)}`, { cache: "no-store" }));
      } catch {
        setSelected(null);
        window.history.replaceState(null, "", "/paid-tasks");
      }
    } else {
      setSelected(null);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (isLoading) return;
    let active = true;
    setLoading(true);
    load()
      .catch((e) => { if (active) setError(message(e)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [isLoading, load]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await fn();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  async function open(id: string | null) {
    window.history.replaceState(null, "", id ? `/paid-tasks?task=${id}` : "/paid-tasks");
    await run(async () => {
      if (id) setSelected(await apiFetch(`/paid-tasks/${id}`, { cache: "no-store" }));
      else setSelected(null);
    });
  }

  async function changed(id: string | null) {
    window.history.replaceState(null, "", id ? `/paid-tasks?task=${id}` : "/paid-tasks");
    await load(id);
  }

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <Navigation />
      <main className={s.main}>
        <h1>{t("Платные задания", "Paid tasks")}</h1>
        <p className={s.muted}>
          {t(
            "Переводы, разметка текстов и простая работа на месте. 1 EUR = 100 ACP. Комиссия платформы — 5%, включена в цену. Публичный чат и помощь с компьютером остаются бесплатными.",
            "Translation, text labeling, and simple on-site work. 1 EUR = 100 ACP. The 5% platform fee is included in the price. Public chat and computer help remain free.",
          )}
        </p>

        {error && <div className={s.error} role="alert" ref={(el) => { el?.scrollIntoView({ block: "center" }); }}>{error}</div>}
        {notice && <div className={s.notice} role="status">{notice}</div>}
        {loading || isLoading ? (
          <p>{t("Загрузка…", "Loading…")}</p>
        ) : !status ? (
          <button onClick={() => void run(() => load())}>{t("Повторить", "Retry")}</button>
        ) : !status.enabled ? (
          <section className={s.card}>{t("Сеть платных заданий пока не включена.", "The paid task network is not enabled yet.")}</section>
        ) : !isAuthenticated ? (
          <section className={s.card}>
            <Link className={s.link} href="/login?next=/paid-tasks">{t("Войти", "Sign in")}</Link>
          </section>
        ) : (
          <>
            {status.paused && (
              <div className={s.notice}>{t("Новые назначения и автоматические выплаты приостановлены.", "New assignments and automatic payments are paused.")}</div>
            )}
            {!status.admitted && (
              <section className={s.card}>
                <p>{t("Сейчас идёт закрытый пилот. Передайте оператору идентификатор своего аккаунта:", "This is a closed pilot. Give your account ID to an operator to request access:")}</p>
                <code>{status.user_id}</code>
              </section>
            )}
            <nav className={s.tabs} aria-label={t("Разделы заданий", "Task sections")}>
              <button className={tab === "tasks" ? s.primary : ""} onClick={() => setTab("tasks")}>{t("Мои задания", "My tasks")}</button>
              {status.admitted && (
                <>
                  <button className={tab === "create" ? s.primary : ""} onClick={() => { setTab("create"); setSelected(null); }}>{t("Создать задание", "Create task")}</button>
                  <button className={tab === "worker" ? s.primary : ""} onClick={() => { setTab("worker"); setSelected(null); }}>{t("Я исполнитель", "Work on tasks")}</button>
                </>
              )}
              {status.admin && (
                <button className={tab === "operator" ? s.primary : ""} onClick={() => { setTab("operator"); setSelected(null); }}>{t("Оператор", "Operator")}</button>
              )}
              <button disabled={busy} onClick={() => void run(() => load(selected?.id ?? null))}>{t("Обновить", "Refresh")}</button>
            </nav>

            <fieldset disabled={busy} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
              {tab === "create" && (
                <CreateTask
                  t={t}
                  lang={lang === "ru" ? "ru" : "en"}
                  run={run}
                  onCreated={async (id) => { setTab("tasks"); await changed(id); }}
                />
              )}
              {tab === "worker" && <WorkerForm t={t} run={run} setNotice={setNotice} />}
              {tab === "tasks" && !selected && (
                <TaskList t={t} tasks={tasks} open={open} />
              )}
              {tab === "operator" && !selected && (
                <Operator
                  t={t}
                  queue={queue}
                  workers={workers}
                  paused={!!status.paused}
                  open={open}
                  run={run}
                  refresh={() => load(null)}
                  setNotice={setNotice}
                />
              )}
              {selected && (tab === "tasks" || tab === "operator") && (
                <TaskDetail
                  key={`${selected.id}:${selected.status}:${selected.assignment_id}`}
                  task={selected}
                  t={t}
                  run={run}
                  changed={changed}
                  close={() => void open(null)}
                />
              )}
            </fieldset>
          </>
        )}
      </main>
    </div>
  );
}

type Run = (fn: () => Promise<void>) => Promise<void>;

function TaskList({ t, tasks, open }: { t: Tr; tasks: Task[]; open: (id: string) => Promise<void> }) {
  return (
    <section className={s.card}>
      <h2>{t("Задания", "Tasks")}</h2>
      {tasks.length === 0 ? (
        <p className={s.muted}>{t("Заданий пока нет.", "No tasks yet.")}</p>
      ) : (
        <div className={s.list}>
          {tasks.map((task) => (
            <button className={s.item} key={task.id} onClick={() => void open(task.id)}>
              <span>
                <strong>{task.terms.title}</strong><br />
                <span className={s.muted}>{categoryName(task.category, t)} · {task.role === "buyer" ? t("Заказчик", "Customer") : task.role === "worker" ? t("Исполнитель", "Worker") : t("Оператор", "Operator")}</span>
              </span>
              <span>{statusName(task.status, t)}<br />€{task.price_eur} · {task.gross_acp} ACP</span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

function CreateTask({ t, lang, run, onCreated }: { t: Tr; lang: "ru" | "en"; run: Run; onCreated: (id: string) => Promise<void> }) {
  const [category, setCategory] = useState<Category>("translation");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [criteria, setCriteria] = useState("");
  const [price, setPrice] = useState("10");
  const [hours, setHours] = useState("48");
  const [sourceLang, setSourceLang] = useState("en");
  const [targetLang, setTargetLang] = useState("de");
  const [source, setSource] = useState("");
  const [glossary, setGlossary] = useState("");
  const [items, setItems] = useState("");
  const [labels, setLabels] = useState("");
  const [controls, setControls] = useState("");
  const [district, setDistrict] = useState("");
  const [address, setAddress] = useState("");
  const [risks, setRisks] = useState("");
  const [rights, setRights] = useState(false);
  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const [aiNote, setAiNote] = useState("");

  const amount = Number(price.replace(",", "."));
  const validPrice = /^\d+(\.\d{1,2})?$/.test(price.replace(",", ".")) && amount >= 1 && amount <= 50;
  const acp = validPrice ? Math.round(amount * 10000) / 100 : 0;
  const fee = Math.round(acp * 5) / 100;

  async function suggest() {
    await run(async () => {
      const r = await post<{ available: boolean; allowed?: boolean; category?: Category; title?: string; criteria?: string[]; reason?: string }>(
        "/suggest", { description, language: lang },
      );
      if (!r.available) {
        setAiNote(t("ИИ сейчас недоступен. Заполните поля самостоятельно.", "AI is currently unavailable. Fill in the fields yourself."));
      } else if (!r.allowed) {
        setAiNote(r.reason || t("Это задание недопустимо.", "This task is not allowed."));
      } else {
        if (r.category) setCategory(r.category);
        if (r.title) setTitle(r.title);
        if (r.criteria) setCriteria(r.criteria.join("\n"));
        setAiNote(t("ИИ подготовил черновик. Проверьте и дополните его.", "AI prepared a draft. Review and complete it."));
      }
    });
  }

  async function create() {
    await run(async () => {
      const body: Record<string, unknown> = {
        request_id: requestId,
        category,
        title,
        description,
        criteria: lines(criteria),
        price_eur: price.replace(",", "."),
        duration_hours: Number(hours),
        rights_confirmed: rights,
      };
      if (category === "translation") {
        const terms: Record<string, string> = {};
        for (const line of lines(glossary)) {
          const index = line.indexOf("=");
          if (index < 1 || !line.slice(index + 1).trim()) {
            throw new Error(t("Запишите термины в формате: исходный термин = перевод.", "Enter glossary terms as: source term = translation."));
          }
          terms[line.slice(0, index).trim()] = line.slice(index + 1).trim();
        }
        Object.assign(body, {
          source_language: sourceLang.trim().toLowerCase(),
          target_language: targetLang.trim().toLowerCase(),
          source_text: source,
          glossary: terms,
        });
      }
      if (category === "labeling") {
        const controlAnswers = lines(controls).map((line) => {
          const index = line.indexOf("=");
          const n = Number(line.slice(0, index).trim());
          if (index < 1 || !Number.isInteger(n) || n < 1) {
            throw new Error(t("Запишите контрольные ответы в формате: номер строки = метка.", "Enter control answers as: line number = label."));
          }
          return { index: n - 1, label: line.slice(index + 1).trim() };
        });
        Object.assign(body, { items: lines(items), labels: lines(labels), controls: controlAnswers });
      }
      if (physical(category)) {
        Object.assign(body, { city: "Köln", district, address, risks });
        if (category === "inventory") body.items = lines(items);
      }
      const task = await post<Task>("", body);
      setRequestId(crypto.randomUUID());
      await onCreated(task.id);
    });
  }

  return (
    <section className={s.card}>
      <h2>{t("Новое задание", "New task")}</h2>
      <form onSubmit={(e) => { e.preventDefault(); void create(); }}>
        <label className={s.field}>
          {t("Описание задания", "Task description")}
          <textarea aria-label={t("Описание задания", "Task description")} required maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <button type="button" disabled={!description.trim()} onClick={() => void suggest()}>
          {t("Подготовить черновик с ИИ", "Prepare a draft with AI")}
        </button>
        {aiNote && <p className={s.muted} role="status">{aiNote}</p>}
        <div className={s.grid}>
          <label className={s.field}>
            {t("Категория", "Category")}
            <select aria-label={t("Категория", "Category")} value={category} onChange={(e) => setCategory(e.target.value as Category)}>
              {categories.map((c) => <option key={c} value={c}>{categoryName(c, t)}</option>)}
            </select>
          </label>
          <label className={s.field}>
            {t("Название", "Title")}
            <input required maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
        </div>

        {category === "translation" && (
          <>
            <div className={s.grid}>
              <label className={s.field}>
                {t("Исходный язык (код)", "Source language (code)")}
                <input required pattern="[A-Za-z]{2,3}" value={sourceLang} onChange={(e) => setSourceLang(e.target.value)} />
              </label>
              <label className={s.field}>
                {t("Язык перевода (код)", "Target language (code)")}
                <input required pattern="[A-Za-z]{2,3}" value={targetLang} onChange={(e) => setTargetLang(e.target.value)} />
              </label>
            </div>
            <label className={s.field}>
              {t("Исходный текст", "Source text")}
              <textarea aria-label={t("Исходный текст", "Source text")} required maxLength={4000} value={source} onChange={(e) => setSource(e.target.value)} />
            </label>
            <label className={s.field}>
              {t("Словарь терминов, необязательно: термин = перевод, по одному в строке", "Optional glossary: term = translation, one per line")}
              <textarea aria-label={t("Словарь терминов, необязательно: термин = перевод, по одному в строке", "Optional glossary: term = translation, one per line")} value={glossary} onChange={(e) => setGlossary(e.target.value)} />
            </label>
          </>
        )}

        {category === "labeling" && (
          <>
            <label className={s.field}>
              {t("Фрагменты текста, по одному в строке", "Text fragments, one per line")}
              <textarea aria-label={t("Фрагменты текста, по одному в строке", "Text fragments, one per line")} required value={items} onChange={(e) => setItems(e.target.value)} />
            </label>
            <label className={s.field}>
              {t("Допустимые метки, по одной в строке", "Allowed labels, one per line")}
              <textarea aria-label={t("Допустимые метки, по одной в строке", "Allowed labels, one per line")} required value={labels} onChange={(e) => setLabels(e.target.value)} />
            </label>
            <label className={s.field}>
              {t("Скрытые контрольные ответы, необязательно: 1 = метка", "Optional hidden control answers: 1 = label")}
              <textarea aria-label={t("Скрытые контрольные ответы, необязательно: 1 = метка", "Optional hidden control answers: 1 = label")} value={controls} onChange={(e) => setControls(e.target.value)} />
            </label>
          </>
        )}

        {physical(category) && (
          <>
            <p className={s.muted}>{t("Физический пилот проводится в Кёльне (Köln), Германия.", "The physical pilot takes place in Cologne (Köln), Germany.")}</p>
            <div className={s.grid}>
              <label className={s.field}>
                {t("Район", "District")}
                <input required maxLength={200} value={district} onChange={(e) => setDistrict(e.target.value)} />
              </label>
              <label className={s.field}>
                {t("Точный адрес", "Exact address")}
                <input required maxLength={200} value={address} onChange={(e) => setAddress(e.target.value)} />
              </label>
            </div>
            <label className={s.field}>
              {t("Условия и известные риски", "Conditions and known risks")}
              <textarea aria-label={t("Условия и известные риски", "Conditions and known risks")} required maxLength={2000} value={risks} onChange={(e) => setRisks(e.target.value)} />
            </label>
            {category === "inventory" && (
              <label className={s.field}>
                {t("Предметы для подсчёта, по одному в строке", "Items to count, one per line")}
                <textarea aria-label={t("Предметы для подсчёта, по одному в строке", "Items to count, one per line")} required value={items} onChange={(e) => setItems(e.target.value)} />
              </label>
            )}
            <Safety t={t} />
          </>
        )}

        <label className={s.field}>
          {t("Критерии приёмки, по одному в строке", "Acceptance criteria, one per line")}
          <textarea aria-label={t("Критерии приёмки, по одному в строке", "Acceptance criteria, one per line")} required value={criteria} onChange={(e) => setCriteria(e.target.value)} />
        </label>
        <div className={s.grid}>
          <label className={s.field}>
            {t("Общая цена, EUR (от 1 до 50)", "Total price, EUR (1 to 50)")}
            <input required type="number" min="1" max="50" step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} />
          </label>
          <label className={s.field}>
            {t("Срок выполнения, часов", "Time to complete, hours")}
            <input required type="number" min="1" max="168" step="1" value={hours} onChange={(e) => setHours(e.target.value)} />
          </label>
        </div>
        {validPrice && (
          <p>{t("Всего", "Total")}: {acp.toFixed(2)} ACP · {t("Исполнителю", "Worker")}: {(acp - fee).toFixed(2)} ACP · {t("Комиссия", "Fee")}: {fee.toFixed(2)} ACP</p>
        )}
        <label className={s.check}>
          <input type="checkbox" required checked={rights} onChange={(e) => setRights(e.target.checked)} />
          {t(
            "Я имею право заказать эту работу. Цифровые материалы открытые или обезличенные; для физической работы у меня есть разрешение на доступ и съёмку.",
            "I am entitled to order this work. Digital materials are public or anonymized; for physical work, I have permission for access and photography.",
          )}
        </label>
        <button className={s.primary} type="submit">{t("Проверить и сохранить черновик", "Check and save draft")}</button>
        <p className={s.muted}>{t("Средства резервируются только после отдельного подтверждения.", "Funds are reserved only after a separate confirmation.")}</p>
      </form>
    </section>
  );
}

function WorkerForm({ t, run, setNotice }: { t: Tr; run: Run; setNotice: (v: string) => void }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [languages, setLanguages] = useState("en, de");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    apiFetch("/paid-tasks/worker", { cache: "no-store" })
      .then((r: { profile: Profile | null }) => {
        if (!active) return;
        const p = r.profile ?? {
          categories: ["translation"],
          languages: ["en", "de"],
          city: "",
          min_payout_acp: "0",
          worker_type: "human",
          available: true,
          consent: false,
          adult_declared: false,
        };
        setProfile(p);
        setLanguages(p.languages.join(", "));
      })
      .catch((e) => { if (active) setError(message(e)); });
    return () => { active = false; };
  }, []);

  if (error) return <div className={s.error} role="alert">{error}</div>;
  if (!profile) return <p>{t("Загрузка…", "Loading…")}</p>;
  const p = profile;
  const update = (patch: Partial<Profile>) => setProfile({ ...p, ...patch });

  return (
    <section className={s.card}>
      <h2>{t("Профиль исполнителя", "Worker profile")}</h2>
      <form onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          const body: Partial<Profile> = { ...p };
          delete body.user_id;
          delete body.adult_verified;
          const r = await post<{ profile: Profile }>("/worker", {
            ...body,
            languages: languages.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean),
          }, "PUT");
          setProfile(r.profile);
          setNotice(t("Профиль сохранён.", "Profile saved."));
        });
      }}>
        <div className={s.checks}>
          {categories.map((c) => (
            <label className={s.check} key={c}>
              <input
                type="checkbox"
                checked={p.categories.includes(c)}
                onChange={(e) => update({ categories: e.target.checked ? [...p.categories, c] : p.categories.filter((x) => x !== c) })}
              />
              {categoryName(c, t)}
            </label>
          ))}
        </div>
        <div className={s.grid}>
          <label className={s.field}>
            {t("Языки через запятую", "Languages, comma-separated")}
            <input value={languages} onChange={(e) => setLanguages(e.target.value)} />
          </label>
          <label className={s.field}>
            {t("Минимальная выплата, ACP", "Minimum payout, ACP")}
            <input type="number" min="0" step="0.01" required value={p.min_payout_acp} onChange={(e) => update({ min_payout_acp: e.target.value })} />
          </label>
          <label className={s.field}>
            {t("Способ выполнения", "How you perform work")}
            <select aria-label={t("Способ выполнения", "How you perform work")} value={p.worker_type} onChange={(e) => update({ worker_type: e.target.value as "human" | "agent" })}>
              <option value="human">{t("Лично", "Personally")}</option>
              <option value="agent">{t("Мой ИИ-агент, результат отправляю я", "My AI agent; I submit the result")}</option>
            </select>
          </label>
          <label className={s.field}>
            {t("Город для физической работы", "City for physical work")}
            <select aria-label={t("Город для физической работы", "City for physical work")} value={p.city} onChange={(e) => update({ city: e.target.value })}>
              <option value="">{t("Не указан", "Not specified")}</option>
              <option value="Köln">Köln</option>
            </select>
          </label>
        </div>
        <label className={s.check}><input type="checkbox" checked={p.consent} onChange={(e) => update({ consent: e.target.checked })} />{t("Я согласен получать предложения заданий и отвечаю за их выполнение.", "I agree to receive task offers and am responsible for completing accepted work.")}</label>
        <label className={s.check}><input type="checkbox" checked={p.available} onChange={(e) => update({ available: e.target.checked })} />{t("Я готов принимать новые задания", "I am available for new tasks")}</label>
        {p.categories.some(physical) && (
          <>
            <label className={s.check}><input type="checkbox" required checked={p.adult_declared} onChange={(e) => update({ adult_declared: e.target.checked })} />{t("Мне исполнилось 18 лет, и я принимаю правила безопасности.", "I am at least 18 years old and accept the safety rules.")}</label>
            <p className={s.muted}>{p.adult_verified ? t("Совершеннолетие подтверждено оператором.", "An operator has verified your adult status.") : t("Перед первым физическим заданием оператор должен подтвердить ваш возраст.", "An operator must verify your age before your first physical task.")}</p>
            <Safety t={t} />
          </>
        )}
        <button className={s.primary} type="submit">{t("Сохранить профиль", "Save profile")}</button>
      </form>
    </section>
  );
}

function Operator({ t, queue, workers, paused, open, run, refresh, setNotice }: {
  t: Tr; queue: Task[]; workers: Profile[]; paused: boolean;
  open: (id: string) => Promise<void>; run: Run; refresh: () => Promise<void>;
  setNotice: (v: string) => void;
}) {
  const [userId, setUserId] = useState("");
  return (
    <>
      <TaskList t={t} tasks={queue} open={open} />
      <section className={s.card}>
        <h2>{t("Управление пилотом", "Pilot management")}</h2>
        <button onClick={() => void run(async () => { await post("/operator/pause", { paused: !paused }); await refresh(); })}>
          {paused ? t("Возобновить назначения и выплаты", "Resume assignments and payments") : t("Приостановить назначения и автоматические выплаты", "Pause assignments and automatic payments")}
        </button>
        <label className={s.field}>
          {t("Идентификатор участника", "Participant account ID")}
          <input value={userId} onChange={(e) => setUserId(e.target.value.trim())} />
        </label>
        <div className={s.actions}>
          {[true, false].map((allow) => (
            <button key={String(allow)} disabled={!userId} onClick={() => void run(async () => {
              await post("/operator/participants", { user_id: userId, admitted: allow });
              setNotice(allow ? t("Участник допущен.", "Participant admitted.") : t("Доступ участника отозван.", "Participant access removed."));
              setUserId("");
            })}>
              {allow ? t("Допустить", "Admit") : t("Отозвать доступ", "Remove access")}
            </button>
          ))}
        </div>
        <h3>{t("Исполнители физической работы", "Physical task workers")}</h3>
        {workers.length === 0 && <p className={s.muted}>{t("Нет исполнителей.", "No workers.")}</p>}
        {workers.map((w) => (
          <div className={s.actions} key={w.user_id}>
            <code>{w.user_id}</code>
            <span>{w.adult_verified ? t("Возраст подтверждён", "Age verified") : t("Ожидает проверки", "Awaiting verification")}</span>
            <button onClick={() => void run(async () => {
              await post(`/operator/workers/${w.user_id}/verify`, { verified: !w.adult_verified });
              await refresh();
            })}>
              {w.adult_verified ? t("Отозвать подтверждение", "Revoke verification") : t("Подтвердить возраст и личность", "Verify age and identity")}
            </button>
          </div>
        ))}
      </section>
    </>
  );
}

function Photo({ task, id, t, remove }: { task: string; id: string; t: Tr; remove?: () => void }) {
  const [url, setUrl] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    let objectUrl = "";
    fetch(`${getApiUrl()}/paid-tasks/${task}/photos/${id}`, {
      credentials: "include",
      headers: { "X-Requested-With": "XMLHttpRequest" },
    })
      .then((r) => {
        if (!r.ok) throw new Error("Photo unavailable");
        return r.blob();
      })
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => { if (active) setFailed(true); });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [task, id]);

  return (
    <div>
      {url ? (
        // Private evidence is loaded with the user's session.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={url} alt={t("Фото подтверждения", "Evidence photo")} />
      ) : <span>{failed ? t("Фото недоступно", "Photo unavailable") : t("Загрузка…", "Loading…")}</span>}
      {remove && <div><button type="button" onClick={remove}>{t("Удалить фото", "Remove photo")}</button></div>}
    </div>
  );
}

async function preparePhoto(file: File): Promise<string> {
  if (!["image/jpeg", "image/png"].includes(file.type)) {
    throw new Error("JPEG / PNG");
  }
  const bitmap = await createImageBitmap(file);
  try {
    const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Image processing unavailable");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    // Keep the encoded request below the public proxy's 1 MB request limit.
    for (const quality of [0.85, 0.7, 0.55, 0.4]) {
      const data = canvas.toDataURL("image/jpeg", quality).split(",")[1];
      if (data && data.length <= 900_000) return data;
    }
    const smaller = document.createElement("canvas");
    smaller.width = Math.max(1, Math.round(canvas.width / 2));
    smaller.height = Math.max(1, Math.round(canvas.height / 2));
    const smallContext = smaller.getContext("2d");
    if (!smallContext) throw new Error("Image processing unavailable");
    smallContext.drawImage(canvas, 0, 0, smaller.width, smaller.height);
    const data = smaller.toDataURL("image/jpeg", 0.6).split(",")[1];
    if (!data || data.length > 900_000) throw new Error("Photo is too large");
    return data;
  } finally {
    bitmap.close();
  }
}

function TaskDetail({ task, t, run, changed, close }: {
  task: Task; t: Tr; run: Run; changed: (id: string | null) => Promise<void>; close: () => void;
}) {
  const [reason, setReason] = useState("");
  const [translation, setTranslation] = useState(task.result?.translation ?? "");
  const [labels, setLabels] = useState<string[]>(task.result?.labels ?? (task.terms.items ?? []).map(() => ""));
  const [counts, setCounts] = useState<string[]>(
    task.result?.counts?.map(String) ?? (task.terms.items ?? []).map(() => ""),
  );
  const [notes, setNotes] = useState(task.result?.notes ?? "");
  const [staff, setStaff] = useState(task.result?.staff_confirmation ?? "");
  const [checked, setChecked] = useState(false);
  const [safety, setSafety] = useState(false);
  const [privacy, setPrivacy] = useState(false);
  const [location, setLocation] = useState<Loc | null>(null);
  const [unavailable, setUnavailable] = useState("");

  const isPhysical = physical(task.category);
  const buyer = task.role === "buyer";
  const worker = task.role === "worker";
  const operator = task.role === "operator";
  const working = worker && ["in_progress", "revision"].includes(task.status);

  function perform(fn: () => Promise<unknown>) {
    void run(async () => {
      const result = await fn();
      if (result && typeof result === "object" && ("left" in result)) {
        await changed(null);
      } else if (operator) {
        await changed(null);
      } else {
        await changed(task.id);
      }
    });
  }

  function act(action: string) {
    perform(() => post(`/${task.id}/actions`, {
      action,
      assignment_id: task.assignment_id,
      reason,
    }));
  }

  function decide(decision: string) {
    perform(() => post(`/${task.id}/decision`, { decision, reason }));
  }

  function locate() {
    if (!navigator.geolocation) {
      setUnavailable(t("Браузер не поддерживает геолокацию", "Browser does not support geolocation"));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setLocation({ latitude: p.coords.latitude, longitude: p.coords.longitude });
        setUnavailable("");
      },
      () => setUnavailable(t("Геолокация недоступна или не разрешена", "Geolocation unavailable or not permitted")),
      { enableHighAccuracy: false, maximumAge: 0, timeout: 10000 },
    );
  }

  const locationBody = location ? { location } : { location_unavailable: unavailable };
  const locationFields = (
    <div>
      <button type="button" onClick={locate}>{t("Однократно передать геолокацию", "Share location once")}</button>
      {location && <p className={s.muted}>{t("Геолокация получена.", "Location received.")}</p>}
      {!location && (
        <label className={s.field}>
          {t("Или укажите, почему геолокации нет", "Or explain why location is unavailable")}
          <input maxLength={300} value={unavailable} onChange={(e) => setUnavailable(e.target.value)} />
        </label>
      )}
    </div>
  );

  const terms = task.terms;
  return (
    <section className={s.card} aria-label={t("Карточка задания", "Task details")}>
      <button onClick={close}>{t("← К списку", "← Back to list")}</button>
      <h2 style={{ marginTop: 16 }}>{terms.title}</h2>
      <p><strong>{statusName(task.status, t)}</strong> · {categoryName(task.category, t)}</p>
      <p className={s.pre}>{terms.description}</p>
      <dl className={s.details}>
        <dt>{t("Общая цена", "Total price")}</dt><dd>€{task.price_eur} = {task.gross_acp} ACP</dd>
        <dt>{t("Исполнителю", "Worker payout")}</dt><dd>{task.payout_acp} ACP</dd>
        <dt>{t("Комиссия 5%", "5% fee")}</dt><dd>{task.fee_acp} ACP</dd>
        <dt>{t("Срок", "Deadline")}</dt><dd>{new Date(task.due_at || task.deadline).toLocaleString()}</dd>
        {task.category === "translation" && (
          <>
            <dt>{t("Перевод", "Translation")}</dt>
            <dd>{terms.source_language} → {terms.target_language}{"\n"}{terms.source_text}</dd>
            {Object.keys(terms.glossary ?? {}).length > 0 && (
              <>
                <dt>{t("Словарь", "Glossary")}</dt>
                <dd>{Object.entries(terms.glossary ?? {}).map(([a, b]) => `${a} = ${b}`).join("\n")}</dd>
              </>
            )}
          </>
        )}
        {task.category === "labeling" && (
          <>
            <dt>{t("Фрагменты", "Fragments")}</dt><dd>{(terms.items ?? []).map((x, i) => `${i + 1}. ${x}`).join("\n")}</dd>
            <dt>{t("Метки", "Labels")}</dt><dd>{(terms.labels ?? []).join(", ")}</dd>
          </>
        )}
        {isPhysical && (
          <>
            <dt>{t("Место", "Location")}</dt>
            <dd>{terms.city}, {terms.district}{terms.address ? `, ${terms.address}` : ""}</dd>
            <dt>{t("Риски", "Risks")}</dt><dd>{terms.risks}</dd>
            {task.category === "inventory" && (
              <><dt>{t("Предметы", "Items")}</dt><dd>{(terms.items ?? []).join(", ")}</dd></>
            )}
          </>
        )}
        <dt>{t("Критерии приёмки", "Acceptance criteria")}</dt><dd>{terms.criteria.join("\n")}</dd>
      </dl>

      {isPhysical && <Safety t={t} />}

      {buyer && task.status === "draft" && (
        <div className={s.actions}>
          <button className={s.primary} onClick={() => perform(() => post(`/${task.id}/fund`, { confirmed_acp: task.gross_acp }))}>
            {t(`Подтвердить и зарезервировать ${task.gross_acp} ACP`, `Confirm and reserve ${task.gross_acp} ACP`)}
          </button>
        </div>
      )}

      {worker && task.status === "offered" && (
        <div className={s.actions}>
          <button className={s.primary} onClick={() => act("accept_offer")}>{t("Принять задание", "Accept task")}</button>
          <button onClick={() => act("decline")}>{t("Отказаться", "Decline")}</button>
        </div>
      )}

      {worker && task.status === "accepted" && (
        <div>
          {isPhysical && (
            <>
              <label className={s.check}>
                <input type="checkbox" checked={safety} onChange={(e) => setSafety(e.target.checked)} />
                {t("Место безопасно, я выполню работу лично и соблюдаю правила.", "The site is safe, and I will perform the work myself and follow the rules.")}
              </label>
              {locationFields}
            </>
          )}
          <div className={s.actions}>
            <button className={s.primary} onClick={() => perform(() => post(`/${task.id}/start`, {
              assignment_id: task.assignment_id,
              safety_confirmed: safety,
              ...(isPhysical ? locationBody : {}),
            }))}>{t("Начать работу", "Start work")}</button>
          </div>
        </div>
      )}

      {task.photos.length > 0 && (
        <>
          <h3>{t("Фотографии", "Photos")}</h3>
          <div className={s.photos}>
            {task.photos.map((p) => p.available ? (
              <Photo
                key={p.id}
                task={task.id}
                id={p.id}
                t={t}
                remove={working ? () => perform(() => apiFetch(`/paid-tasks/${task.id}/photos/${p.id}`, { method: "DELETE" })) : undefined}
              />
            ) : <span key={p.id}>{t("Фото удалено по истечении срока хранения", "Photo deleted after the retention period")}</span>)}
          </div>
        </>
      )}

      {working && (
        <form onSubmit={(e) => {
          e.preventDefault();
          perform(() => post(`/${task.id}/submit`, {
            assignment_id: task.assignment_id,
            translation: task.category === "translation" ? translation : "",
            labels: task.category === "labeling" ? labels : [],
            counts: task.category === "inventory" ? counts.map(Number) : [],
            notes,
            checklist_confirmed: checked,
            staff_confirmation: staff,
            ...(isPhysical ? locationBody : {}),
          }));
        }}>
          <h3>{t("Сдать результат", "Submit result")}</h3>
          {task.verification && <p className={s.error}>{task.verification.reason}</p>}
          {task.category === "translation" && (
            <label className={s.field}>
              {t("Перевод", "Translation")}
              <textarea aria-label={t("Перевод", "Translation")} required maxLength={8000} value={translation} onChange={(e) => setTranslation(e.target.value)} />
            </label>
          )}
          {task.category === "labeling" && (terms.items ?? []).map((item, i) => (
            <label className={s.field} key={i}>
              {i + 1}. {item}
              <select aria-label={`${i + 1}. ${item}`} required value={labels[i] ?? ""} onChange={(e) => setLabels(labels.map((v, j) => j === i ? e.target.value : v))}>
                <option value="">{t("Выберите метку", "Choose a label")}</option>
                {(terms.labels ?? []).map((label) => <option key={label} value={label}>{label}</option>)}
              </select>
            </label>
          ))}
          {task.category === "inventory" && (terms.items ?? []).map((item, i) => (
            <label className={s.field} key={i}>
              {item}
              <input required type="number" min="0" max="100000" step="1" value={counts[i] ?? ""} onChange={(e) => setCounts(counts.map((v, j) => j === i ? e.target.value : v))} />
            </label>
          ))}
          {isPhysical && (
            <>
              <label className={s.check}>
                <input type="checkbox" checked={privacy} onChange={(e) => setPrivacy(e.target.checked)} />
                {t("На фото нет лиц посторонних, документов и автомобильных номеров.", "The photos do not show bystanders' faces, documents, or vehicle license plates.")}
              </label>
              <label className={s.field}>
                {t("Добавить фото (JPEG или PNG, до 3 фото)", "Add photo (JPEG or PNG, up to 3 photos)")}
                <input
                  type="file"
                  accept="image/jpeg,image/png"
                  disabled={!privacy || task.photos.length >= 3}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) perform(async () => post(`/${task.id}/photos`, {
                      assignment_id: task.assignment_id,
                      data_base64: await preparePhoto(file),
                      privacy_confirmed: privacy,
                    }));
                  }}
                />
              </label>
              {task.category === "inventory" && (
                <label className={s.field}>
                  {t("Подтверждение сотрудника, необязательно", "Optional staff confirmation")}
                  <input maxLength={300} value={staff} onChange={(e) => setStaff(e.target.value)} />
                </label>
              )}
              <label className={s.field}>
                {t("Отчёт о выполнении", "Completion report")}
                <textarea aria-label={t("Отчёт о выполнении", "Completion report")} required maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />
              </label>
              <label className={s.check}>
                <input type="checkbox" required checked={checked} onChange={(e) => setChecked(e.target.checked)} />
                {t("Я выполнил задание согласно условиям.", "I completed the task according to its terms.")}
              </label>
              {locationFields}
            </>
          )}
          <button className={s.primary} type="submit">{t("Отправить на проверку", "Submit for review")}</button>
        </form>
      )}

      {!working && task.result && (
        <>
          <h3>{t("Результат", "Result")}</h3>
          {task.result.translation && <p className={s.pre}>{task.result.translation}</p>}
          {task.result.labels && <ol>{task.result.labels.map((v, i) => <li key={i}>{terms.items?.[i]} — {v}</li>)}</ol>}
          {task.result.counts && <ul>{task.result.counts.map((v, i) => <li key={i}>{terms.items?.[i]}: {v}</li>)}</ul>}
          {task.result.notes && <p className={s.pre}>{task.result.notes}</p>}
          {task.result.staff_confirmation && <p>{t("Подтверждение сотрудника", "Staff confirmation")}: {task.result.staff_confirmation}</p>}
        </>
      )}
      {!working && task.verification && (
        <p className={s.muted}>{t("Проверка", "Verification")}: {task.verification.reason}</p>
      )}

      {!["paid", "refunded", "cancelled", "rejected"].includes(task.status) && (
        <div>
          <h3>{t("Действия", "Actions")}</h3>
          <label className={s.field}>
            {t("Причина, комментарий или решение", "Reason, comment, or decision")}
            <textarea aria-label={t("Причина, комментарий или решение", "Reason, comment, or decision")} maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <div className={s.actions}>
            {buyer && ["review", "manual_review"].includes(task.status) && (
              <button className={s.primary} onClick={() => act("accept_result")}>{t("Принять результат и оплатить", "Accept result and pay")}</button>
            )}
            {(buyer || worker) && ["review", "manual_review", "revision"].includes(task.status) && (
              <button disabled={!reason.trim()} onClick={() => act("dispute")}>{t("Открыть спор", "Open dispute")}</button>
            )}
            {(buyer || worker) && ["disputed", "incident", "manual_review"].includes(task.status) && (
              <button disabled={!reason.trim()} onClick={() => act("comment")}>{t("Добавить комментарий", "Add comment")}</button>
            )}
            {buyer && !["disputed", "incident"].includes(task.status) && (
              <button className={s.danger} onClick={() => act("cancel")}>{t("Отменить задание", "Cancel task")}</button>
            )}
            {worker && ["accepted", "in_progress", "revision"].includes(task.status) && (
              <button disabled={task.status !== "accepted" && !reason.trim()} onClick={() => act("withdraw")}>{t("Прекратить работу", "Withdraw from task")}</button>
            )}
            {worker && isPhysical && ["accepted", "in_progress", "revision"].includes(task.status) && (
              <button className={s.danger} disabled={!reason.trim()} onClick={() => act("incident")}>{t("Остановить и сообщить о проблеме", "Stop and report a problem")}</button>
            )}
            {operator && task.status === "pending_review" && (
              <>
                <button className={s.primary} disabled={!reason.trim()} onClick={() => decide("approve")}>{t("Одобрить задание", "Approve task")}</button>
                <button className={s.danger} disabled={!reason.trim()} onClick={() => decide("reject")}>{t("Отклонить задание", "Reject task")}</button>
              </>
            )}
            {operator && ["manual_review", "disputed", "incident"].includes(task.status) && (
              <>
                <button className={s.primary} disabled={!reason.trim()} onClick={() => decide("pay")}>{t("Выплатить исполнителю", "Pay worker")}</button>
                <button disabled={!reason.trim()} onClick={() => decide("refund")}>{t("Вернуть средства заказчику", "Refund customer")}</button>
                {task.status === "incident" && (
                  <button disabled={!reason.trim()} onClick={() => decide("reassign")}>{t("Передать другому исполнителю", "Reassign to another worker")}</button>
                )}
              </>
            )}
          </div>
        </div>
      )}

      <h3>{t("История", "History")}</h3>
      <ul className={s.muted}>
        {task.events.map((e, i) => (
          <li key={i}>
            {new Date(e.created_at).toLocaleString()} — {eventName(e.action, t)}
            {e.detail ? `: ${e.detail}` : ""}
          </li>
        ))}
      </ul>
    </section>
  );
}

function eventName(action: string, t: Tr) {
  const names: Record<string, [string, string]> = {
    created: ["Создано", "Created"],
    funded: ["Средства зарезервированы", "Funds reserved"],
    offered: ["Предложено исполнителю", "Offered"],
    declined: ["Исполнитель отказался", "Declined"],
    accepted_offer: ["Исполнитель принял задание", "Offer accepted"],
    started: ["Работа начата", "Started"],
    photo_uploaded: ["Фото загружено", "Photo uploaded"],
    photo_deleted: ["Фото удалено", "Photo deleted"],
    submitted: ["Результат отправлен", "Result submitted"],
    withdrawn: ["Исполнитель прекратил работу", "Worker withdrew"],
    incident: ["Работа остановлена", "Work stopped"],
    cancelled: ["Отменено", "Cancelled"],
    disputed: ["Открыт спор", "Dispute opened"],
    comment: ["Комментарий", "Comment"],
    paid: ["Выплачено", "Paid"],
    refunded: ["Возврат", "Refunded"],
    expired: ["Срок истёк", "Expired"],
    manual_review: ["Передано оператору", "Sent to operator"],
    screening_approve: ["Одобрено оператором", "Approved by operator"],
    screening_reject: ["Отклонено оператором", "Rejected by operator"],
    operator_reassigned: ["Переназначено оператором", "Reassigned by operator"],
  };
  return names[action] ? t(...names[action]) : action;
}
