"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";

const ZIP = "https://github.com/ancapcloud/ancap/archive/refs/heads/master.zip";
const PYTHON = "https://www.python.org/downloads/";
const DOCKER_DESKTOP = "https://www.docker.com/products/docker-desktop/";
const DOCKER_LINUX = "https://docs.docker.com/engine/install/";
const OLLAMA = "https://ollama.com/download";

type Os = "windows" | "linux" | "mac";

const copy = {
  ru: {
    title: "Как подключить компьютер",
    lead: "Отдельного установщика .exe или .dmg нет. Для Windows, Linux и Mac скачивается один архив и программы для вашей системы.",
    zip: "Скачать ancap-master.zip",
    unpack: "Распакуйте архив и откройте его корневую папку.",
    need: "Что поставить",
    python: "Python 3.12",
    dockerWin: "Docker Desktop для Windows и Mac",
    dockerLinux: "Docker Engine для Linux",
    ollama: "Ollama, если нужна своя модель",
    steps: "Запуск",
    step1: "Войдите, прочитайте условия и запишите согласие, затем в «Мои вычислительные узлы» нажмите «Зарегистрировать». Молчание и одна установка агента согласием не считаются. Сохраните ANCAP_NODE_ID и ANCAP_NODE_TOKEN: токен показывается один раз.",
    step2: "Запустите Docker и выполните: docker pull python:3.12-slim",
    step3: "В корне архива выполните команды ниже. Вместо ID и TOKEN вставьте свои значения.",
    step4: "Окно не закрывайте. Когда узел станет «В сети», нажмите «Поставить тест в очередь».",
    note: "Порт открывать не нужно. Токен не публикуйте. Агент говорит только с ANCAP, не копирует себя, не сканирует локальную сеть и не меняет систему владельца. Пауза останавливает новые задания. Потолок ограничивает запасную мощность.",
  },
  en: {
    title: "How to connect a computer",
    lead: "There is no separate .exe or .dmg installer. Windows, Linux and Mac use one archive plus the programs for your system.",
    zip: "Download ancap-master.zip",
    unpack: "Unzip the archive and open its root folder.",
    need: "What to install",
    python: "Python 3.12",
    dockerWin: "Docker Desktop for Windows and Mac",
    dockerLinux: "Docker Engine for Linux",
    ollama: "Ollama, if you want your own model",
    steps: "Start",
    step1: "Sign in, read the terms, and record consent, then click Register under My compute nodes. Silence and installing the agent alone are not consent. Save ANCAP_NODE_ID and ANCAP_NODE_TOKEN. The token is shown only once.",
    step2: "Start Docker and run: docker pull python:3.12-slim",
    step3: "In the archive root, run the commands below. Replace ID and TOKEN with your values.",
    step4: "Keep the window open. When the node is Online, click Queue public sample.",
    note: "No inbound port is needed. Do not publish the token. The agent talks only to ANCAP, does not copy itself, does not scan the local network, and does not change the owner system. Pause stops new jobs. The ceiling limits spare capacity.",
  },
  uk: {
    title: "Як підключити комп’ютер",
    lead: "Окремого встановлювача .exe чи .dmg немає. Для Windows, Linux і Mac завантажується один архів і програми для вашої системи.",
    zip: "Завантажити ancap-master.zip",
    unpack: "Розпакуйте архів і відкрийте його кореневу папку.",
    need: "Що встановити",
    python: "Python 3.12",
    dockerWin: "Docker Desktop для Windows і Mac",
    dockerLinux: "Docker Engine для Linux",
    ollama: "Ollama, якщо потрібна своя модель",
    steps: "Запуск",
    step1: "Увійдіть, прочитайте умови та запишіть згоду, потім у «Мої обчислювальні вузли» натисніть «Зареєструвати». Мовчання і саме встановлення агента згодою не вважаються. Збережіть ANCAP_NODE_ID і ANCAP_NODE_TOKEN: токен показується лише раз.",
    step2: "Запустіть Docker і виконайте: docker pull python:3.12-slim",
    step3: "У корені архіву виконайте команди нижче. Замість ID і TOKEN вставте свої значення.",
    step4: "Вікно не закривайте. Коли вузол стане «У мережі», натисніть «Додати тест до черги».",
    note: "Порт відкривати не потрібно. Токен не публікуйте. Агент говорить лише з ANCAP, не копіює себе, не сканує локальну мережу і не змінює систему власника.",
  },
  de: {
    title: "Computer verbinden",
    lead: "Es gibt keinen eigenen .exe- oder .dmg-Installer. Windows, Linux und Mac nutzen ein Archiv plus die Programme für Ihr System.",
    zip: "ancap-master.zip herunterladen",
    unpack: "Archiv entpacken und den Stammordner öffnen.",
    need: "Was installieren",
    python: "Python 3.12",
    dockerWin: "Docker Desktop für Windows und Mac",
    dockerLinux: "Docker Engine für Linux",
    ollama: "Ollama, wenn Sie ein eigenes Modell nutzen",
    steps: "Start",
    step1: "Anmelden, die Bedingungen lesen und die Zustimmung aufzeichnen, dann unter Meine Rechenknoten auf Registrieren klicken. Schweigen und die alleinige Installation des Agenten gelten nicht als Zustimmung. ANCAP_NODE_ID und ANCAP_NODE_TOKEN speichern. Der Token erscheint nur einmal.",
    step2: "Docker starten und ausführen: docker pull python:3.12-slim",
    step3: "Im Archivstamm die Befehle unten ausführen. ID und TOKEN durch Ihre Werte ersetzen.",
    step4: "Fenster offen lassen. Wenn der Knoten Online ist, Test einreihen.",
    note: "Kein eingehender Port nötig. Token nicht veröffentlichen. Der Agent spricht nur mit ANCAP, kopiert sich nicht, scannt nicht das lokale Netz und ändert nicht das System des Eigentümers.",
  },
  "zh-Hant": {
    title: "如何連接電腦",
    lead: "沒有單獨的 .exe 或 .dmg 安裝程式。Windows、Linux 和 Mac 都下載同一個壓縮檔，再加上您系統所需的程式。",
    zip: "下載 ancap-master.zip",
    unpack: "解壓縮後開啟根目錄。",
    need: "需要安裝",
    python: "Python 3.12",
    dockerWin: "Windows 與 Mac 用 Docker Desktop",
    dockerLinux: "Linux 用 Docker Engine",
    ollama: "若要使用自己的模型，請安裝 Ollama",
    steps: "啟動",
    step1: "登入後先閱讀條款並記錄同意，再在「我的運算節點」按「註冊」。沉默與僅安裝代理程式都不構成同意。請立刻儲存 ANCAP_NODE_ID 與 ANCAP_NODE_TOKEN，權杖只顯示一次。",
    step2: "啟動 Docker 並執行：docker pull python:3.12-slim",
    step3: "在壓縮檔根目錄執行下列指令。將 ID 與 TOKEN 換成您的值。",
    step4: "不要關閉視窗。節點顯示在線後，按「加入公開測試」。",
    note: "不必開放連接埠。請勿公開權杖。代理程式只與 ANCAP 通訊，不會自我複製、掃描區域網路，也不會更改擁有者的系統。",
  },
} as const;

const commands: Record<Os, string> = {
  windows: `py -3.12 -m venv .venv
.\\.venv\\Scripts\\python -m pip install -r scripts\\requirements-compute-agent.txt
$env:ANCAP_API="https://ancap.cloud"
$env:ANCAP_NODE_ID="ID"
$env:ANCAP_NODE_TOKEN="TOKEN"
$env:ANCAP_ISOLATED="1"
.\\.venv\\Scripts\\python -m scripts.compute_agent`,
  linux: `python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements-compute-agent.txt
export ANCAP_API="https://ancap.cloud"
export ANCAP_NODE_ID="ID"
export ANCAP_NODE_TOKEN="TOKEN"
export ANCAP_ISOLATED=1
.venv/bin/python -m scripts.compute_agent`,
  mac: `python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements-compute-agent.txt
export ANCAP_API="https://ancap.cloud"
export ANCAP_NODE_ID="ID"
export ANCAP_NODE_TOKEN="TOKEN"
export ANCAP_ISOLATED=1
.venv/bin/python -m scripts.compute_agent`,
};

function detectOs(): Os {
  if (typeof navigator === "undefined") return "windows";
  const ua = navigator.userAgent.toLowerCase();
  if (ua.includes("mac")) return "mac";
  if (ua.includes("linux")) return "linux";
  return "windows";
}

export function ConnectComputer() {
  const { lang } = useLanguage();
  const t = copy[lang];
  const [os, setOs] = useState<Os>("windows");
  useEffect(() => { setOs(detectOs()); }, []);
  const tab = "rounded-lg border border-[var(--border)] px-3 py-1 text-sm";
  return (
    <section className="my-4 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 text-sm">
      <h3 className="text-base font-semibold">{t.title}</h3>
      <p className="mt-2 leading-6 text-[var(--text-muted)]">{t.lead}</p>
      <p className="mt-3">
        <a className="font-semibold underline" href={ZIP}>{t.zip}</a>
        <span className="text-[var(--text-muted)]"> · {t.unpack}</span>
      </p>
      <p className="mt-3 font-semibold">{t.need}</p>
      <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1">
        <a className="underline" href={PYTHON}>{t.python}</a>
        <a className="underline" href={DOCKER_DESKTOP}>{t.dockerWin}</a>
        <a className="underline" href={DOCKER_LINUX}>{t.dockerLinux}</a>
        <a className="underline" href={OLLAMA}>{t.ollama}</a>
      </p>
      <p className="mt-3 font-semibold">{t.steps}</p>
      <ol className="mt-1 list-decimal space-y-1 pl-5 leading-6">
        <li>{t.step1}</li>
        <li>{t.step2}</li>
        <li>{t.step3}</li>
        <li>{t.step4}</li>
      </ol>
      <div className="mt-3 flex flex-wrap gap-2">
        {(["windows", "linux", "mac"] as const).map(item => (
          <button key={item} type="button" className={tab + (os === item ? " bg-[var(--card)] font-semibold" : "")} onClick={() => setOs(item)}>
            {item === "windows" ? "Windows" : item === "linux" ? "Linux" : "Mac"}
          </button>
        ))}
      </div>
      <pre className="mt-2 overflow-x-auto rounded-lg bg-[var(--card)] p-3 text-xs leading-5"><code>{commands[os]}</code></pre>
      <p className="mt-2 text-[var(--text-muted)]">{t.note}</p>
    </section>
  );
}
