import { Suspense } from "react";
import type { Metadata } from "next";
import { HomePage } from "./HomePage";
import { homepageMetadata } from "@/lib/homeSeo";
import { readRequestLanguage } from "@/lib/requestLanguage";

export async function generateMetadata(): Promise<Metadata> {
  return homepageMetadata(await readRequestLanguage());
}

export default function Page() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[var(--bg)]" aria-hidden />}>
      <HomePage />
    </Suspense>
  );
}
