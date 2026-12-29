import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/proof-center");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/proof-center"];
  return <><PublicPageSchema path="/proof-center" title={title} description={description}/>{children}</>;
}
