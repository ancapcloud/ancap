import PostalMime from "postal-mime";

export const maxMailBytes = 2 * 1024 * 1024;

export async function mailPreview(data: ArrayBuffer) {
  if (!data.byteLength || data.byteLength > maxMailBytes) throw new Error("size");
  const mail = await PostalMime.parse(data, {
    forceRfc822Attachments: true, maxNestingDepth: 16, maxPartCount: 100, maxHeadersSize: 65536,
  });
  const body = mail.text?.replaceAll("\r\n", "\n").trim();
  if (!body || !mail.headers.length) throw new Error("empty");
  const subject = mail.subject?.trim();
  return [subject && "Betreff: " + subject, body].filter(Boolean).join("\n\n");
}
