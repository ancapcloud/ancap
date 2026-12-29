import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { TermsView } from "@/components/legal/LegalViews";

export const metadata = publicPageMetadata("/legal/terms");

export default function TermsPage() {
  return <><PublicPageSchema path="/legal/terms" title={sitePages["/legal/terms"][0]} description={sitePages["/legal/terms"][1]}/><TermsView /></>;
}
