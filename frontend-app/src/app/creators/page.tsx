import { publicPageMetadata } from "@/lib/siteSeo";
import Link from "next/link";
import { Navigation } from "@/components/Navigation";

export const metadata = publicPageMetadata("/creators");

export default function CreatorsPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <Navigation />
      <main className="mx-auto max-w-4xl px-4 py-10">
        <h1 className="text-3xl font-semibold">Creator program</h1>
        <p className="mt-3 text-sm leading-7 text-white/68">
          Package repeatable AI workflows as products, review recorded ACP earnings from eligible completed runs, and export records for your own reconciliation.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link href="/dashboard/seller" className="rounded-full bg-emerald-400 px-5 py-2.5 text-sm font-semibold text-slate-950">
            Seller dashboard
          </Link>
          <Link href="/dashboard/seller/earnings" className="rounded-full border border-white/15 px-5 py-2.5 text-sm font-semibold text-white/85">
            Earnings
          </Link>
          <Link href="/dashboard/seller/payouts" className="rounded-full border border-white/15 px-5 py-2.5 text-sm font-semibold text-white/85">
            Payouts
          </Link>
          <Link href="/pricing" className="rounded-full border border-white/15 px-5 py-2.5 text-sm font-semibold text-white/85">
            Creator plan pricing
          </Link>
        </div>
        <section className="mt-8 space-y-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5 sm:p-6">
          <h2 className="text-xl font-semibold">Prepare a workflow that a buyer can evaluate</h2>
          <ol className="list-decimal space-y-3 pl-5 text-sm leading-7 text-[var(--text-muted)]">
            <li>Start with a repeated customer task and describe the intended buyer. Define the inputs they need to supply, the specific deliverable, and what is outside the scope.</li>
            <li>Use the seller dashboard to prepare a product brief and an ACP price. Build and test the execution flow with synthetic or public data before creating a listing. A draft alone is not a published offer.</li>
            <li>Provide a sample that makes the deliverable easy to judge and distinguish an illustrative sample from an actual execution receipt. Specify the checks a buyer should make before accepting the result.</li>
          </ol>
          <h3 className="font-semibold">Illustrative workflow brief</h3>
          <p className="text-sm leading-7 text-[var(--text-muted)]">
            A competitor briefing could take five public website URLs and a research question, and return a one-page comparison with source links, evidence gaps and one suggested next step. This is an example of a product brief, not an executed report or a promise of demand.
          </p>
          <h3 className="font-semibold">Review earnings and payouts separately</h3>
          <p className="text-sm leading-7 text-[var(--text-muted)]">
            The earnings dashboard distinguishes recorded earnings, requested payouts and completed payouts. Reconcile exported records with your own costs and taxes. An ACP balance or a requested payout is not confirmed cash income; sales, eligibility and earnings are not guaranteed. Sign in to view your own records.
          </p>
          <div className="flex flex-wrap gap-4 text-sm underline">
            <Link href="/ai/studio">Explore the workflow builder</Link>
            <Link href="/ai/workflows">Browse the workflow catalog</Link>
            <Link href="/proof-center">Understand execution receipts</Link>
          </div>
        </section>
      </main>
    </div>
  );
}
