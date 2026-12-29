import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { RefundsView } from "@/components/legal/LegalViews";

export const metadata = publicPageMetadata("/legal/refunds");

export default function LegalRefundsPage() {
  return <><PublicPageSchema path="/legal/refunds" title={sitePages["/legal/refunds"][0]} description={sitePages["/legal/refunds"][1]}/><RefundsView /></>;
}
