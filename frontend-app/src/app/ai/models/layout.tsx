import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/ai/models");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/ai/models"];
  return <><PublicPageSchema path="/ai/models" title={title} description={description}/>{children}</>;
}
