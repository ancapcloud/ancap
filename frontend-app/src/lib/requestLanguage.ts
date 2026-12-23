import { cookies, headers } from "next/headers";
import { detectPreferredLanguage } from "@/lib/language";
import type { Language } from "@/locales/translations";

export async function readRequestLanguage(): Promise<Language> {
  const cookieStore = await cookies();
  const headerStore = await headers();
  return detectPreferredLanguage({
    cookieLang: cookieStore.get("ancap-lang")?.value,
    countryCode:
      headerStore.get("x-vercel-ip-country") ||
      headerStore.get("cf-ipcountry") ||
      headerStore.get("x-country-code") ||
      headerStore.get("cloudfront-viewer-country"),
    acceptLanguage: headerStore.get("accept-language"),
  });
}
