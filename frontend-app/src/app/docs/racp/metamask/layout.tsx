import { sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/docs/racp/metamask"];
  return <><PublicPageSchema path="/docs/racp/metamask" title={title} description={description}/>{children}</>;
}
