import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/quests");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/quests"];
  return <><PublicPageSchema path="/quests" title={title} description={description}/>{children}</>;
}
