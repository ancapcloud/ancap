import { publicPageMetadata } from "@/lib/siteSeo";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import Link from "next/link";
import {notFound} from "next/navigation";
import {tools, toolGuides} from "@/lib/startTools";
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
  const guide=toolGuides[tool as keyof typeof tools];
  return <main className="mx-auto max-w-5xl space-y-5 px-5 py-10">
    <PublicPageSchema path={"/tools/"+tool} title={title} description={description}/>
    <Link href="/" className="font-semibold">← ANCAP</Link>
    <h1 className="text-3xl font-semibold">{title}</h1>
    <p>{description} Use public text only. Guest limits apply.</p>
    <HomeChatDialog example={example}/>
    <section aria-labelledby="tool-guide-heading" className="space-y-4 rounded-2xl border border-[var(--border)] p-5 sm:p-6">
      <h2 id="tool-guide-heading" className="text-xl font-semibold">{guide.heading}</h2>
      <ol className="list-decimal space-y-3 pl-5 text-sm leading-6">
        {guide.steps.map(step=><li key={step}>{step}</li>)}
      </ol>
      <div className="space-y-2 rounded-xl border border-[var(--border)] p-4 text-sm leading-6">
        <h3 className="font-semibold">{guide.exampleLabel}</h3>
        <p><strong>Example prompt:</strong> {example}</p>
        <p><strong>Editorial example, not a live AI result:</strong> {guide.exampleAnswer}</p>
      </div>
      <p className="text-sm leading-6">{guide.review}</p>
      <div className="flex flex-wrap gap-4 text-sm underline">
        <Link href="/ai/workflows">Browse workflows</Link>
        <Link href="/proof-center">Understand execution receipts</Link>
      </div>
    </section>
    <nav className="flex flex-wrap gap-4 underline">{Object.entries(tools).filter(([key])=>key!==tool).map(([key,[name]])=>
      <Link key={key} href={"/tools/"+key}>{name}</Link>)}</nav>
    <StartLinks/>
  </main>;
}
