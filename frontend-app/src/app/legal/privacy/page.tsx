import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { PrivacyView } from "@/components/legal/LegalViews";

export const metadata = publicPageMetadata("/legal/privacy");

export default function PrivacyPage() {
  return <><PublicPageSchema path="/legal/privacy" title={sitePages["/legal/privacy"][0]} description={sitePages["/legal/privacy"][1]}/><PrivacyView /></>;
}
