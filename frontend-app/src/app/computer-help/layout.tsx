import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/computer-help");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/computer-help"];
  return <><PublicPageSchema path="/computer-help" title={title} description={description}/>{children}</>;
}
