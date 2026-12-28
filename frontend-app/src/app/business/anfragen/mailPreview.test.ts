import { expect, test } from "vitest";
import { mailPreview, maxMailBytes } from "./mailPreview";

const encode = (text: string) => new TextEncoder().encode(text).buffer;

test("decodes German subject and text without sender and attachment", async () => {
  const raw = ["From: user@example.org", "Subject: =?UTF-8?Q?T=C3=BCr?=",
    "Content-Type: multipart/mixed; boundary=part", "", "--part",
    "Content-Type: text/plain; charset=utf-8", "Content-Transfer-Encoding: quoted-printable",
    "", "Schl=C3=BCssel fehlt", "--part", "Content-Type: text/plain",
    "Content-Disposition: attachment; filename=hidden.txt", "", "private", "--part--"].join("\r\n");
  expect(await mailPreview(encode(raw))).toBe("Betreff: Tür\n\nSchlüssel fehlt");
});

test("rejects empty or oversized messages", async () => {
  await expect(mailPreview(encode("Subject: Hallo\r\n\r\n"))).rejects.toThrow();
  await expect(mailPreview(new ArrayBuffer(maxMailBytes + 1))).rejects.toThrow();
});
