import { Suspense } from "react";
import type { Metadata } from "next";
import { HomePage } from "./HomePage";
import { homeFaq, homepageMetadata } from "@/lib/homeSeo";
import { readRequestLanguage } from "@/lib/requestLanguage";

export async function generateMetadata(): Promise<Metadata> {
  return homepageMetadata(await readRequestLanguage());
}

export default async function Page() {
  const lang = await readRequestLanguage();
  const url = new URL("/", process.env.NEXT_PUBLIC_SITE_URL || "https://ancap.cloud").href;
  const schema = {
    "@context": "https://schema.org",
    "@graph": [
      { "@type": "Organization", "@id": url + "#organization", name: "ANCAP", url },
      { "@type": "WebSite", name: "ANCAP", url, publisher: { "@id": url + "#organization" } },
      {
        "@type": "FAQPage", url: url + "#faq", inLanguage: lang,
        mainEntity: homeFaq[lang].map(([name, text]) => ({
          "@type": "Question", name, acceptedAnswer: { "@type": "Answer", text },
        })),
      },
    ],
  };
  return (
    <Suspense fallback={<div className="min-h-screen bg-[var(--bg)]" aria-hidden />}>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(schema).replace(/</g, "\\u003c") }} />
      <HomePage />
    </Suspense>
  );
}
