import { Suspense } from "react";
import { pageMetadata } from "@/lib/siteSeo";
import { LoginForm } from "./LoginForm";

export const metadata=pageMetadata("/login","Sign in","Sign in to your ANCAP account to manage your workflows, wallet and execution receipts.",false);

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[var(--bg)]" aria-hidden />}>
      <LoginForm />
    </Suspense>
  );
}
