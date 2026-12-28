import { compareJson, type ChangeStatus } from "./savedVersionDiff";

// Compare the fields represented by the editor, not the raw API definition.
// Opening an older revision fills missing UI defaults and normalizes its
// comma-separated assets. Project name is derived from the current project,
// not an independently editable workflow field; project ID still matters.
type EditorDefinition = {
  name: string;
  project_id: string;
  steps: {slug:string;inputs:Record<string,unknown>;model_offer_id?:string}[];
  inputs: Record<string,unknown>;
  coin_ids: string[];
  require_review: boolean;
  connection_ids: string[];
  provider_connection_id: string|null;
  test_cases: {name:string;required_text:string[]}[];
};

function projection(d:EditorDefinition, fallbackLanguage:string) {
  const {project_name: _derived, ...inputs}=d.inputs || {};
  return {
    name:d.name, project_id:d.project_id,
    steps:d.steps.map(s=>({slug:s.slug,inputs:s.inputs || {},...(s.model_offer_id ? {model_offer_id:s.model_offer_id} : {})})),
    inputs:{...inputs,task_description:String(inputs.task_description || ""),
      language:typeof inputs.language === "string" && inputs.language ? inputs.language : fallbackLanguage},
    coin_ids:d.coin_ids.join(", ").split(",").map(s=>s.trim()).filter(Boolean),
    require_review:d.require_review, connection_ids:d.connection_ids,
    provider_connection_id:d.provider_connection_id || null, test_cases:d.test_cases,
  };
}

export function editorRevisionStatus(editor:EditorDefinition, saved:EditorDefinition|undefined, fallbackLanguage:string): ChangeStatus {
  if(!saved)return "unknown";
  return compareJson(projection(editor,fallbackLanguage),projection(saved,fallbackLanguage));
}
