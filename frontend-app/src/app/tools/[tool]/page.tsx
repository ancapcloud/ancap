import { publicPageMetadata } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import Link from "next/link";
import {notFound} from "next/navigation";
import {tools} from "@/lib/startTools";
import {HomeChatDialog} from "@/components/HomeChatDialog";
import {StartLinks} from "@/components/StartLinks";

type Props={params:Promise<{tool:string}>};
export function generateStaticParams(){return Object.keys(tools).map(tool=>({tool}));}
function entry(tool:string){
  if(!Object.prototype.hasOwnProperty.call(tools,tool))notFound();
  return tools[tool as keyof typeof tools];
}
export async function generateMetadata({params}:Props){
  const {tool}=await params;
  entry(tool);
  return publicPageMetadata(("/tools/"+tool) as Parameters<typeof publicPageMetadata>[0]);
}
export default async function Page({params}:Props){
  const {tool}=await params;
  const [title,description,example]=entry(tool);
  return <main className="mx-auto max-w-5xl space-y-5 px-5 py-10">
    <PublicPageSchema path={"/tools/"+tool} title={title} description={description}/>
    <Link href="/" className="font-semibold">← ANCAP</Link>
    <h1 className="text-3xl font-semibold">{title}</h1>
    <p>{description} Use public text only. Guest limits apply.</p>
    <HomeChatDialog example={example}/>
    <nav className="flex flex-wrap gap-4 underline">{Object.entries(tools).filter(([key])=>key!==tool).map(([key,[name]])=>
      <Link key={key} href={"/tools/"+key}>{name}</Link>)}</nav>
    <StartLinks/>
  </main>;
}
