import AIHub from "./AIHub";
import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/ai");
export default function Page(){
  return <><PublicPageSchema path="/ai" title={sitePages["/ai"][0]} description={sitePages["/ai"][1]}/><AIHub/></>;
}
