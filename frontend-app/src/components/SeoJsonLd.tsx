import { SITE_URL } from "@/lib/siteSeo";

export function JsonLd({data}:{data:Record<string,unknown>}) {
  return <script type="application/ld+json" dangerouslySetInnerHTML={{__html:JSON.stringify(data).replace(/</g,"\\u003c")}}/>;
}

export function PublicPageSchema({path,title,description,type="WebPage"}:{path:string;title:string;description:string;type?:"WebPage"|"CollectionPage"}) {
  return <JsonLd data={{"@context":"https://schema.org","@type":type,"name":title,"description":description,"url":SITE_URL+path,"isPartOf":{"@type":"WebSite","name":"ANCAP","url":SITE_URL}}}/>;
}
