import { sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/ai/studio"];
  return <><PublicPageSchema path="/ai/studio" title={title} description={description}/>{children}</>;
}
