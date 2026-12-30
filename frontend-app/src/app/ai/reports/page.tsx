import type { Metadata } from "next";
import { PublicPageSchema } from "@/components/SeoJsonLd";
import { sitePages } from "@/lib/siteSeo";
import ReportsClient from "./ReportsClient";
import { isReportRecovery, reportPageMetadata, type ReportSearchParams } from "./reportSeo";

type Props = {searchParams: Promise<ReportSearchParams>};

export async function generateMetadata({searchParams}: Props): Promise<Metadata> {
  return reportPageMetadata(await searchParams);
}

export default async function ReportPage({searchParams}: Props) {
  const publicGuide = !isReportRecovery(await searchParams);
  return <>
    {publicGuide && <PublicPageSchema path="/ai/reports" title={sitePages["/ai/reports"][0]} description={sitePages["/ai/reports"][1]}/>}
    <ReportsClient publicGuide={publicGuide}/>
  </>;
}
