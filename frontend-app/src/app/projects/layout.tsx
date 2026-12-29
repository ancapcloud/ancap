import { publicPageMetadata, sitePages } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
export const metadata=publicPageMetadata("/projects");
export default function ProjectsLayout({children}:{children:React.ReactNode}){
  return <><PublicPageSchema path="/projects" title={sitePages["/projects"][0]} description={sitePages["/projects"][1]} type="CollectionPage"/>{children}</>;
}
