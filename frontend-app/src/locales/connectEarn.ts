import type { Language } from "./translations";

export type ConnectEarnCopy = {
  title: string;
  lead: string;
  oneSystem: string;
  depends: string;
  signIn: string;
  setupTitle: string;
  setupLead: string;
  setupNeedConsent: string;
  windows: string;
  linux: string;
  macos: string;
  copy: string;
  copied: string;
  tokenHidden: string;
  earningsTitle: string;
  earningsLead: string;
  recordedTotal: string;
  recordedNode: string;
  noPayouts: string;
  nodesTitle: string;
  noNodes: string;
  online: string;
  offline: string;
  paused: string;
  marketplace: string;
  noMarketplace: string;
  sellerGets: string;
  buyerPays: string;
};

const en: ConnectEarnCopy = {
  title: "Connect a computer and earn ACP",
  lead: "ANCAP is one system of many small joined nodes. A computer, server, or smaller node can offer spare capacity. The AI lives on the whole joined system, not on one machine.",
  oneSystem: "Connecting can pay ACP only after completed useful work. Income is not guaranteed.",
  depends: "Earnings depend on whether the system took work, whether the machine was free, whether the needed model was present, and whether the work finished.",
  signIn: "Sign in to get the setup command",
  setupTitle: "One setup command",
  setupLead: "After recorded consent, paste one command for this computer, server, or smaller node. The command installs the needed parts, registers the node, and stores the token only on that machine.",
  setupNeedConsent: "Join still requires recorded consent to the User Agreement and node reward terms. Silence and installing the agent alone are not consent.",
  windows: "Windows",
  linux: "Linux",
  macos: "macOS",
  copy: "Copy command",
  copied: "Copied",
  tokenHidden: "The node token is stored only on the computer. This page does not show it.",
  earningsTitle: "Recorded earnings",
  earningsLead: "These amounts are ACP already written for completed work. If nothing is recorded, the page shows zero. Estimated or invented payouts are not shown.",
  recordedTotal: "Recorded total",
  recordedNode: "Recorded node earnings",
  noPayouts: "No payouts yet",
  nodesTitle: "Your nodes",
  noNodes: "No node has joined yet.",
  online: "Online",
  offline: "Offline",
  paused: "Paused",
  marketplace: "Listed marketplace prices",
  noMarketplace: "No marketplace model is listed right now. This page does not invent a price.",
  sellerGets: "Seller receives",
  buyerPays: "Buyer pays",
};

export const connectEarnByLang: Record<Language, ConnectEarnCopy> = {
  en,
  ru: {
    title: "Подключить компьютер и получать ACP",
    lead: "ANCAP — одна система из многих маленьких вступивших нод. Компьютер, сервер или меньший узел может дать запасную мощность. ИИ живёт на всей вступившей системе, не на одной машине.",
    oneSystem: "Подключение может приносить ACP только за завершённую полезную работу. Доход не гарантирован.",
    depends: "Доход зависит от того, взяла ли система работу, была ли машина свободна, была ли нужная модель и завершилась ли работа.",
    signIn: "Войти, чтобы получить команду установки",
    setupTitle: "Одна команда установки",
    setupLead: "После записанного согласия вставьте одну команду для этого компьютера, сервера или меньшего узла. Команда ставит нужные части, регистрирует узел и прячет токен только на этой машине.",
    setupNeedConsent: "Вступление по-прежнему требует записанного согласия с условиями использования и условиями вознаграждения узла. Молчание и одна установка агента согласием не считаются.",
    windows: "Windows",
    linux: "Linux",
    macos: "macOS",
    copy: "Скопировать команду",
    copied: "Скопировано",
    tokenHidden: "Токен узла хранится только на компьютере. Эта страница его не показывает.",
    earningsTitle: "Записанный заработок",
    earningsLead: "Здесь только ACP, которые реестр уже записал за завершённую работу. Если записей нет, страница показывает ноль. Оценка и выдуманные выплаты не показываются.",
    recordedTotal: "Записанный итог",
    recordedNode: "Записанный заработок узла",
    noPayouts: "Пока нет выплат",
    nodesTitle: "Ваши узлы",
    noNodes: "Ни один узел ещё не вступил.",
    online: "В сети",
    offline: "Нет связи",
    paused: "Пауза",
    marketplace: "Цены из списка маркетплейса",
    noMarketplace: "Сейчас в маркетплейсе нет модели. Страница не выдумывает цену.",
    sellerGets: "Продавец получает",
    buyerPays: "Покупатель платит",
  },
  uk: {
    title: "Підключити комп’ютер і отримувати ACP",
    lead: "ANCAP — одна система з багатьох маленьких вузлів, що вступили. Комп’ютер, сервер або менший вузол може дати запасну потужність. ШІ живе на всій системі, що вступила, а не на одній машині.",
    oneSystem: "Підключення може приносити ACP лише за завершену корисну роботу. Дохід не гарантовано.",
    depends: "Дохід залежить від того, чи взяла система роботу, чи була машина вільна, чи була потрібна модель і чи завершилася робота.",
    signIn: "Увійти, щоб отримати команду встановлення",
    setupTitle: "Одна команда встановлення",
    setupLead: "Після записаної згоди вставте одну команду для цього комп’ютера, сервера або меншого вузла. Команда ставить потрібні частини, реєструє вузол і ховає токен лише на цій машині.",
    setupNeedConsent: "Вступ і далі вимагає записаної згоди з умовами використання та умовами винагороди вузла. Мовчання і саме встановлення агента згодою не вважаються.",
    windows: "Windows",
    linux: "Linux",
    macos: "macOS",
    copy: "Скопіювати команду",
    copied: "Скопійовано",
    tokenHidden: "Токен вузла зберігається лише на комп’ютері. Ця сторінка його не показує.",
    earningsTitle: "Записаний заробіток",
    earningsLead: "Тут лише ACP, які реєстр уже записав за завершену роботу. Якщо записів немає, сторінка показує нуль. Оцінка і вигадані виплати не показуються.",
    recordedTotal: "Записаний підсумок",
    recordedNode: "Записаний заробіток вузла",
    noPayouts: "Поки немає виплат",
    nodesTitle: "Ваші вузли",
    noNodes: "Жоден вузол ще не вступив.",
    online: "У мережі",
    offline: "Немає зв’язку",
    paused: "Пауза",
    marketplace: "Ціни зі списку маркетплейсу",
    noMarketplace: "Зараз у маркетплейсі немає моделі. Сторінка не вигадує ціну.",
    sellerGets: "Продавець отримує",
    buyerPays: "Покупець платить",
  },
  de: {
    title: "Computer verbinden und ACP verdienen",
    lead: "ANCAP ist ein System aus vielen kleinen beigetretenen Knoten. Ein Computer, Server oder kleinerer Knoten kann freie Kapazität geben. Die KI lebt auf dem ganzen beigetretenen System, nicht auf einer Maschine.",
    oneSystem: "Eine Verbindung kann ACP nur für abgeschlossene nützliche Arbeit zahlen. Einkommen ist nicht garantiert.",
    depends: "Das Einkommen hängt davon ab, ob das System Arbeit nahm, die Maschine frei war, das nötige Modell vorhanden war und die Arbeit endete.",
    signIn: "Anmelden, um den Einrichtungsbefehl zu erhalten",
    setupTitle: "Ein Einrichtungsbefehl",
    setupLead: "Nach aufgezeichneter Zustimmung einen Befehl für diesen Computer, Server oder kleineren Knoten einfügen. Der Befehl installiert die nötigen Teile, registriert den Knoten und speichert den Token nur auf dieser Maschine.",
    setupNeedConsent: "Der Beitritt verlangt weiter die aufgezeichnete Zustimmung zu den Nutzungsbedingungen und den Vergütungsbedingungen. Schweigen und die alleinige Installation des Agenten gelten nicht als Zustimmung.",
    windows: "Windows",
    linux: "Linux",
    macos: "macOS",
    copy: "Befehl kopieren",
    copied: "Kopiert",
    tokenHidden: "Der Knotentoken liegt nur auf dem Computer. Diese Seite zeigt ihn nicht.",
    earningsTitle: "Aufgezeichnete Einnahmen",
    earningsLead: "Diese Beträge sind ACP, die bereits für abgeschlossene Arbeit geschrieben wurden. Ohne Eintrag zeigt die Seite null. Geschätzte oder erfundene Auszahlungen erscheinen nicht.",
    recordedTotal: "Aufgezeichnete Summe",
    recordedNode: "Aufgezeichnete Knoteneinnahmen",
    noPayouts: "Noch keine Auszahlungen",
    nodesTitle: "Ihre Knoten",
    noNodes: "Noch kein Knoten beigetreten.",
    online: "Online",
    offline: "Offline",
    paused: "Pausiert",
    marketplace: "Gelistete Marktplatzpreise",
    noMarketplace: "Derzeit ist kein Marktplatzmodell gelistet. Diese Seite erfindet keinen Preis.",
    sellerGets: "Verkäufer erhält",
    buyerPays: "Käufer zahlt",
  },
  "zh-Hant": {
    title: "連接電腦並賺取 ACP",
    lead: "ANCAP 是由許多已加入小節點組成的一套系統。電腦、伺服器或更小的節點可以提供備用容量。AI 運行在整個已加入的系統上，而不是單一機器。",
    oneSystem: "連接只有在完成有用工作後才可能支付 ACP。收入沒有保證。",
    depends: "收入取決於系統是否接下工作、機器是否空閒、是否有所需模型，以及工作是否完成。",
    signIn: "登入以取得安裝命令",
    setupTitle: "一條安裝命令",
    setupLead: "記錄同意後，為這台電腦、伺服器或較小節點貼上一條命令。命令會安裝所需部分、註冊節點，並只在該機器上保存權杖。",
    setupNeedConsent: "加入仍需對使用條款與節點報酬條款作出已記錄的同意。沉默以及僅安裝代理程式都不算同意。",
    windows: "Windows",
    linux: "Linux",
    macos: "macOS",
    copy: "複製命令",
    copied: "已複製",
    tokenHidden: "節點權杖只存在電腦上。本頁不會顯示它。",
    earningsTitle: "已記錄收益",
    earningsLead: "這些金額是帳本已為完成工作寫入的 ACP。若沒有紀錄，頁面顯示零。不顯示估計或虛構的支付。",
    recordedTotal: "已記錄合計",
    recordedNode: "已記錄節點收益",
    noPayouts: "尚無支付",
    nodesTitle: "你的節點",
    noNodes: "尚無節點加入。",
    online: "在線",
    offline: "離線",
    paused: "已暫停",
    marketplace: "市集列出的價格",
    noMarketplace: "目前市集沒有列出模型。本頁不會虛構價格。",
    sellerGets: "賣家收到",
    buyerPays: "買家支付",
  },
};
