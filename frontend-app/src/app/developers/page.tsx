import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { DevelopersContent } from "./DevelopersContent";

export const metadata = publicPageMetadata("/developers");

export default function DevelopersPage() {
  const [title,description]=sitePages["/developers"];
  return <><PublicPageSchema path="/developers" title={title} description={description}/><DevelopersContent /></>;
}
