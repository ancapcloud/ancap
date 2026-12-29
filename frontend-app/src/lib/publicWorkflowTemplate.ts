import { cache } from "react";
import { getFallbackWorkflowTemplate, type WorkflowTemplate } from "./workflowStore";
import { getServerApiBase, serverApiFetch } from "./serverApi";
import { validWorkflowSlug } from "./siteSeo";

/** Same public detail endpoint for run pages, metadata and sample outlines.
 * Never invent a sample for an unknown slug. */
export const getPublicWorkflowTemplate = cache(async (slug:string):Promise<WorkflowTemplate|null>=>{
  if(!validWorkflowSlug(slug))return null;
  try {
    const res=await serverApiFetch(`${getServerApiBase()}/workflow-store/templates/${encodeURIComponent(slug)}`,{next:{revalidate:60}});
    if(res.ok) {
      const row=await res.json() as WorkflowTemplate;
      if(row.slug===slug && typeof row.title==="string" && typeof row.summary==="string" && Array.isArray(row.output_items))return row;
    }
  } catch { /* use the existing bounded reference catalogue */ }
  return getFallbackWorkflowTemplate(slug);
});
