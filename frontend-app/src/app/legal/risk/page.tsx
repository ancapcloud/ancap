import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { RiskDisclosureView } from "@/components/legal/LegalViews";

export const metadata = publicPageMetadata("/legal/risk");

export default function LegalRiskPage() {
  return <><PublicPageSchema path="/legal/risk" title={sitePages["/legal/risk"][0]} description={sitePages["/legal/risk"][1]}/><RiskDisclosureView /></>;
}
