import { sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/developers"];
  return <><PublicPageSchema path="/developers" title={title} description={description}/>{children}</>;
}
