import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { WelcomeGrantView } from "@/components/legal/LegalViews";

export const metadata = publicPageMetadata("/legal/welcome-grant");

export default function LegalWelcomeGrantPage() {
  return <><PublicPageSchema path="/legal/welcome-grant" title={sitePages["/legal/welcome-grant"][0]} description={sitePages["/legal/welcome-grant"][1]}/><WelcomeGrantView /></>;
}
