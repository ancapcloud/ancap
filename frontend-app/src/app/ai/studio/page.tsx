import { publicPageMetadata } from "@/lib/siteSeo";
import { WorkflowStudio } from "./WorkflowStudio";
import { readRequestLanguage } from "@/lib/requestLanguage";
import { StudioPublicGuide } from "./StudioPublicGuide";
export const metadata = publicPageMetadata("/ai/studio");
export default async function Page() { return <><WorkflowStudio /><StudioPublicGuide lang={await readRequestLanguage()}/></>; }
