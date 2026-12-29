import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/economy");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/economy"];
  return <><PublicPageSchema path="/economy" title={title} description={description}/>{children}</>;
}
