import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/earn-calculator");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/earn-calculator"];
  return <><PublicPageSchema path="/earn-calculator" title={title} description={description}/>{children}</>;
}
