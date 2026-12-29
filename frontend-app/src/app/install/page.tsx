import { publicPageMetadata } from "@/lib/siteSeo";
import { Navigation } from "@/components/Navigation";
import { WorkflowFooter, presentationStyles as s } from "@/components/WorkflowPresentation";
import { WebInstallGuide } from "@/components/WebInstallGuide";

export const metadata = publicPageMetadata("/install");

export default function InstallPage() {
  return <div className={s.shell} style={{ position: "relative", zIndex: 1 }}>
    <Navigation />
    <main className={s.main}><WebInstallGuide standalone /></main>
    <WorkflowFooter />
  </div>;
}
