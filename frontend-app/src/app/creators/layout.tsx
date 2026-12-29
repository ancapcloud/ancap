import { sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/creators"];
  return <><PublicPageSchema path="/creators" title={title} description={description}/>{children}</>;
}
