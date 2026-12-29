"use client";

import { SectionLanguageProvider } from "@/components/LanguageProvider";
import { aeternaByLang } from "@/locales/aeterna";

export function AeternaLanguage({ children }: { children: React.ReactNode }) {
  return (
    <SectionLanguageProvider prefix="aeternaPage." dictionary={aeternaByLang}>
      {children}
    </SectionLanguageProvider>
  );
}
