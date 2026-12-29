import Link from "next/link";
import { notFound } from "next/navigation";
import { Navigation } from "@/components/Navigation";
import type { WorkflowTemplate } from "@/lib/workflowStore";
import { resolveSampleTemplate } from "@/lib/resolveSampleTemplate";
import { pageMetadata, conciseDescription } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { getEditorialSample, QUALITY_NOTE, SAMPLE_DISCLAIMER } from "@/lib/workflowSamples";
import { servicePriceParts } from "@/lib/servicePrice";

type SampleReport = { score: string; summary: string; sections: { title: string; body: string }[]; quality_contract: string[] };

const shellBySlug: Record<string, SampleReport> = {
  "token-launch-audit-pack": {
    score: "Not assessed — evidence required",
    summary: "Illustrative launch checklist only. Readiness requires independent review of real product, liquidity, disclosures and venue requirements.",
    quality_contract: ["Launch assessment status", "Gap matrix", "Priority fixes"],
    sections: [
      { title: "Launch assessment status", body: "No score or launch recommendation is assigned. Gather current asset identity, liquidity and disclosure evidence." },
      { title: "Gap matrix", body: "This page lists sections. It is not a paid audit. A missing document is not a readiness finding." },
      { title: "Priority fixes", body: "Review real product claims, treasury controls and the selected venue’s eligibility requirements before any submission." },
    ],
  },
};

function sampleForWorkflow(workflow: WorkflowTemplate): SampleReport {
  const slug=workflow.slug;
  const editorial = getEditorialSample(slug);
  if (editorial) return editorial;
  return shellBySlug[slug] || {
    score: "Outline only",
    summary: `${workflow.title} sample: ${workflow.summary}`,
    quality_contract: workflow.output_items.slice(0, 4),
    sections: workflow.output_items.slice(0, 4).map((title) => ({
      title,
      body: "Illustrative section outline from the public template. No workflow has been executed.",
    })),
  };
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const workflow = await resolveSampleTemplate(slug);
  if(!workflow)return {title:"Sample report not found",robots:{index:false,follow:true}};
  const editorial=getEditorialSample(slug);
  return pageMetadata("/sample-reports/"+slug,workflow.title+" — sample output",
    conciseDescription(editorial ? editorial.summary : "Illustrative output outline for "+workflow.title+". "+workflow.summary),
    Boolean(editorial));
}

export default async function SampleReportPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const workflow = await resolveSampleTemplate(slug);
  if (!workflow) notFound();
  const sample = sampleForWorkflow(workflow);
  const price = servicePriceParts(workflow);
  const full = Boolean(getEditorialSample(slug));
  const unassessedReview = slug === "token-risk-report" || slug === "token-risk-report-pro" || slug === "token-launch-audit-pack";

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      {full && <PublicPageSchema path={"/sample-reports/"+slug} title={workflow.title+" — sample output"} description={sample.summary}/>}
      <Navigation />
      <main className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="mb-6">
          <Link href="/ai/workflows" className="text-sm text-emerald-300 hover:text-emerald-200">
            Back to workflow store
          </Link>
        </div>

        <section className="rounded-3xl border border-emerald-400/20 bg-emerald-400/[0.06] p-6 sm:p-8">
          <div className="text-xs uppercase tracking-[0.18em] text-emerald-200/75">Sample output</div>
          <h1 className="mt-3 text-3xl font-semibold tracking-[-0.04em] sm:text-5xl">{workflow.title} — sample output</h1>
          <p className="mt-4 max-w-3xl text-sm leading-7 text-white/72 sm:text-base">{sample.summary}</p>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-amber-100/90">{full ? SAMPLE_DISCLAIMER : "Illustrative outline only. No task has been executed or purchased, and no outcome, inspection or service completion is claimed."}</p>
          <div className="mt-6 grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-white/10 bg-black/15 p-4">
              <div className="text-xs uppercase tracking-[0.18em] text-white/45">{unassessedReview ? "Assessment status" : "Sample score"}</div>
              <div className={`mt-2 text-xl font-semibold ${unassessedReview ? "text-amber-100" : "text-emerald-300"}`}>{sample.score}</div>
            </div>
            <div className="rounded-2xl border border-white/10 bg-black/15 p-4">
              <div className="text-xs uppercase tracking-[0.18em] text-white/45">Price</div>
              <div className="mt-2 text-xl font-semibold text-white/92">{price.eur || workflow.price.amount}</div>
              <p className="mt-2 text-sm text-white/65">{price.acp} settlement</p>
              <p className="mt-1 text-sm text-white/55">{price.racp} · display equivalent, not a market price</p>
            </div>
            <div className="rounded-2xl border border-white/10 bg-black/15 p-4">
              <div className="text-xs uppercase tracking-[0.18em] text-white/45">Proof</div>
              <div className="mt-2 text-xl font-semibold text-white/92">{full ? "Receipt-ready sample" : "No execution receipt"}</div>
            </div>
          </div>
        </section>

        <section className="mt-6 grid gap-6 lg:grid-cols-[1fr_0.72fr]">
          <article className="rounded-3xl border border-white/10 bg-white/[0.03] p-6">
            <h2 className="text-2xl font-semibold tracking-[-0.03em]">
              {full ? "Full sample report" : "What the full report includes"}
            </h2>
            <p className="mt-3 text-sm leading-6 text-white/62">{QUALITY_NOTE}</p>
            <div className="mt-5 grid gap-4">
              {sample.sections.map((section) => (
                <section key={section.title} className="rounded-2xl border border-white/10 bg-black/15 p-4">
                  <h3 className="font-semibold text-white/90">{section.title}</h3>
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-white/70">{section.body}</p>
                </section>
              ))}
            </div>
          </article>

          <aside className="rounded-3xl border border-white/10 bg-white/[0.03] p-6">
            <div className="text-sm font-semibold text-white/90">Ready to generate your own?</div>
            <p className="mt-3 text-sm leading-6 text-white/65">
              The live workflow creates a persistent run, pricing snapshot, payment intent, and proof bundle for the exact inputs you submit.
            </p>
            <div className="mt-5 flex flex-col gap-3">
              <Link href={`/ai/run/${workflow.slug}`} className="rounded-full bg-emerald-400 px-5 py-3 text-center text-sm font-semibold text-slate-950 transition hover:opacity-90">
                Buy this workflow
              </Link>
              <Link href="/token-snapshot" className="rounded-full border border-white/15 px-5 py-3 text-center text-sm font-semibold text-white/85 transition hover:border-white/30 hover:text-white">
                Start with free snapshot
              </Link>
            </div>
          </aside>
        </section>
      </main>
    </div>
  );
}
