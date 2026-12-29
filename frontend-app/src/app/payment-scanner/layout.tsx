import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/payment-scanner");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/payment-scanner"];
  return <><PublicPageSchema path="/payment-scanner" title={title} description={description}/>{children}</>;
}
