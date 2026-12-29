import { cache } from "react";
import { notFound } from "next/navigation";
import { getServerApiBase, serverApiFetch } from "@/lib/serverApi";
import { pageMetadata, conciseDescription, validWorkflowSlug } from "@/lib/siteSeo";
import { getFallbackWorkflowBundle, type WorkflowBundle } from "@/lib/workflowStore";
import BundleView from "./BundleView";

type Props = { params: Promise<{ bundle: string }> };

const readBundle = cache(async (slug: string): Promise<WorkflowBundle> => {
  if (!validWorkflowSlug(slug)) notFound();
  const response = await serverApiFetch(
    getServerApiBase() + "/workflow-store/bundles/" + slug,
    { cache: "no-store" },
  ).catch(() => null);
  if (response?.ok) {
    const bundle: WorkflowBundle = await response.json();
    if (bundle.slug === slug && Array.isArray(bundle.workflow_slugs) && Array.isArray(bundle.output_items)) {
      return bundle;
    }
  }
  const fallback = getFallbackWorkflowBundle(slug);
  if (fallback) return fallback;
  if (response?.status === 404) notFound();
  throw new Error("Bundle catalog unavailable");
});

export async function generateMetadata({ params }: Props) {
  const bundle = await readBundle((await params).bundle);
  return pageMetadata("/ai/bundles/" + bundle.slug, bundle.title + " workflow bundle",
    conciseDescription(bundle.summary + " " + bundle.description));
}

export default async function Page({ params }: Props) {
  const bundle = await readBundle((await params).bundle);
  return <BundleView key={bundle.slug} bundle={bundle} />;
}
