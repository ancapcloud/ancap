import { pageMetadata, conciseDescription, validWorkflowSlug } from "@/lib/siteSeo";
import { getServerApiBase, serverApiFetch } from "@/lib/serverApi";

export async function generateMetadata({params}:{params:Promise<{slug:string}>}){
  const {slug}=await params;
  if(validWorkflowSlug(slug)){
    try{
      // Anonymous public read only. Owner-only drafts must not enter crawler metadata.
      const res=await serverApiFetch(`${getServerApiBase()}/economy/projects/${encodeURIComponent(slug)}`,{cache:"no-store"});
      if(res.ok){
        const project=await res.json();
        if(project.slug===slug&&project.status==="published"&&typeof project.title==="string"&&typeof project.summary==="string"){
          return pageMetadata("/economy/"+slug,project.title,conciseDescription(project.summary));
        }
      }
    }catch{ /* noindex if public metadata is unavailable */ }
  }
  return pageMetadata("/economy","Project details","View a project and its recorded tasks on ANCAP.",false);
}
export default function Layout({children}:{children:React.ReactNode}){return children;}
