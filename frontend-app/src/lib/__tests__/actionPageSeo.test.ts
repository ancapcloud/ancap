import { expect, it } from "vitest";
import sitemap from "../../app/sitemap";
import { metadata as mail } from "../../app/mail/connect/layout";
import { metadata as create } from "../../app/pay/create/layout";
import { metadata as checkout } from "../../app/pay/[code]/layout";
import { metadata as invoice } from "../../app/invoices/layout";
import { metadata as merchant } from "../../app/merchant/layout";

it("keeps credential and commerce action routes out of the public sitemap", () => {
  const cases = [
    ["/mail/connect", mail], ["/pay/create", create], ["/pay/[code]", checkout],
    ["/invoices", invoice], ["/merchant", merchant],
  ] as const;
  const urls = sitemap().map(row=>new URL(row.url).pathname);
  const titles = new Set<unknown>();
  for (const [path,meta] of cases) {
    expect(meta.robots, path).toEqual({index:false,follow:true});
    expect(meta.alternates, path).toBeUndefined();
    expect(titles.has(JSON.stringify(meta.title)), path).toBe(false);
    titles.add(JSON.stringify(meta.title));
    expect(urls).not.toContain(path);
  }
  expect(urls.some(path=>path.startsWith("/pay/"))).toBe(false);
  expect(checkout.openGraph?.url).toBe("/pay");
  expect(JSON.stringify(checkout)).not.toContain("[code]");
});
