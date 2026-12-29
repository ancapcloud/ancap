import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { LegalHubView } from "@/components/legal/LegalViews";

export const metadata = publicPageMetadata("/legal");

export default function LegalHubPage() {
  return <><PublicPageSchema path="/legal" title={sitePages["/legal"][0]} description={sitePages["/legal"][1]}/><LegalHubView /></>;
}
