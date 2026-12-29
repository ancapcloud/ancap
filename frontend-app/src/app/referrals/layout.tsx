import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/referrals");
export default function Layout({children}:{children:React.ReactNode}){
  const [title,description]=sitePages["/referrals"];
  return <><PublicPageSchema path="/referrals" title={title} description={description}/>{children}</>;
}
