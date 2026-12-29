import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import EconomyCatalogContent from "./EconomyCatalogContent";

export const metadata=publicPageMetadata("/economy");
export default function EconomyCatalogPage(){
  const [title,description]=sitePages["/economy"];
  return <><PublicPageSchema path="/economy" title={title} description={description}/><EconomyCatalogContent/></>;
}
