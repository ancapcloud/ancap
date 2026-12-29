import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/connect-earn");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/connect-earn"];
  return <><PublicPageSchema path="/connect-earn" title={title} description={description}/>{children}</>;
}
