import { cache } from "react";
import { getFallbackWorkflowTemplate, type WorkflowTemplate } from "./workflowStore";
import { getServerApiBase, serverApiFetch } from "./serverApi";

export const resolveSampleTemplate = cache(async (slug: string): Promise<WorkflowTemplate | null> => {
  if (!/^[a-z0-9][a-z0-9-]{0,127}$/.test(slug)) return null;
  const local = getFallbackWorkflowTemplate(slug);
  if (local) return local;

  const response = await serverApiFetch(getServerApiBase() + "/workflow-store/templates/" + slug, {
    next: { revalidate: 60 },
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("Workflow catalog unavailable");
  const template: WorkflowTemplate = await response.json();
  if (template.slug !== slug || !Array.isArray(template.output_items)) {
    throw new Error("Invalid workflow template");
  }
  return template;
});
