"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { answerFilename, evidenceManifest, verifyAnswerBytes } from "./answerEvidence";
import type { OrderDetail } from "./orderDetail";

const labels = {
  en: { checking:"Checking saved answer…", unavailable:"A matching answer hash is unavailable. The answer cannot be exported as verified.", matched:"Saved answer matches SHA-256.", limits:"This hash covers the stored answer at read time, not independent proof of its accuracy, delivery time or payment. The receipt and model references are not signed. Download both files to check the text later.", text:"Download exact answer (.txt)", manifest:"Download hash record (.json)" },
  ru: { checking:"Проверяем сохранённый ответ…", unavailable:"Совпадающий хеш ответа недоступен. Выгрузка с подтверждённым совпадением отключена.", matched:"Сохранённый ответ совпадает с SHA-256.", limits:"Хеш относится к сохранённому ответу на момент чтения, не доказывает его точность, время доставки или оплату. Ссылки на квитанцию и модели не подписаны. Скачайте оба файла для последующей сверки текста.", text:"Скачать точный ответ (.txt)", manifest:"Скачать запись хеша (.json)" },
  uk: { checking:"Перевіряємо збережену відповідь…", unavailable:"Відповідний хеш недоступний. Експорт з підтвердженим збігом вимкнено.", matched:"Збережена відповідь відповідає SHA-256.", limits:"Хеш стосується збереженої відповіді на момент читання, не доводить її точність, час доставки чи оплату. Посилання на квитанцію та моделі не підписані. Завантажте обидва файли для подальшої перевірки.", text:"Завантажити точну відповідь (.txt)", manifest:"Завантажити запис хешу (.json)" },
  de: { checking:"Gespeicherte Antwort wird geprüft…", unavailable:"Kein übereinstimmender Antwort-Hash verfügbar. Der Export mit bestätigter Übereinstimmung ist deaktiviert.", matched:"Gespeicherte Antwort stimmt mit SHA-256 überein.", limits:"Der Hash bezieht sich auf die gespeicherte Antwort zum Lesezeitpunkt und belegt weder Richtigkeit noch Lieferzeit oder Zahlung unabhängig. Beleg- und Modellreferenzen sind nicht signiert. Laden Sie beide Dateien zur späteren Prüfung herunter.", text:"Exakte Antwort herunterladen (.txt)", manifest:"Hash-Datensatz herunterladen (.json)" },
  "zh-Hant": { checking:"正在比對已儲存的回覆…", unavailable:"沒有相符的回覆雜湊，無法匯出已確認相符的回覆。", matched:"已儲存的回覆與 SHA-256 相符。", limits:"雜湊涵蓋讀取時已儲存的回覆，並非準確性、交付時間或付款的獨立證明。收據和模型參考資料未經簽署。請下載兩個檔案以便日後比對。", text:"下載完整回覆 (.txt)", manifest:"下載雜湊紀錄 (.json)" },
};

function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  try {
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
  } finally {
    URL.revokeObjectURL(url);
  }
}

// Mounted only for the current authenticated snapshot; refresh/account changes
// discard this state. Verification is local and never makes a server request.
export function AnswerEvidence({order}: {order: OrderDetail}) {
  const {lang} = useLanguage();
  const t = labels[lang];
  const [verified, setVerified] = useState<{order:OrderDetail; bytes:Uint8Array<ArrayBuffer> | null} | null>(null);
  useEffect(() => {
    let active = true;
    if (order.answer !== null && order.answer_sha256) {
      void verifyAnswerBytes(order.answer, order.answer_sha256).then(bytes => {
        if (active) setVerified({order, bytes});
      });
    }
    return () => {active = false;};
  }, [order]);

  if (order.answer === null) return null;
  if (!order.answer_sha256) return <p className="text-sm">{t.unavailable}</p>;
  if (verified?.order !== order) return <p role="status">{t.checking}</p>;
  if (!verified.bytes) return <p role="alert">{t.unavailable}</p>;
  const bytes = verified.bytes, hash = order.answer_sha256;
  return <section className="grid gap-2 rounded-xl border border-[var(--border)] p-3">
    <p>{t.matched}</p>
    <code className="break-all text-xs">{hash}</code>
    <p className="text-sm text-[var(--text-muted)]">{t.limits}</p>
    <div className="flex flex-wrap gap-2">
      <button className="rounded-xl border px-3 py-2" onClick={() => download(new Blob([bytes], {type:"text/plain;charset=utf-8"}), answerFilename(hash))}>{t.text}</button>
      <button className="rounded-xl border px-3 py-2" onClick={() => download(new Blob([JSON.stringify(evidenceManifest(order),null,2)], {type:"application/json"}), `ancap-answer-${hash}.json`)}>{t.manifest}</button>
    </div>
  </section>;
}
