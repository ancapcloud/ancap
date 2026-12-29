import type { MetadataRoute } from "next";
import { publicSitePaths, SITE_URL, validWorkflowSlug } from "@/lib/siteSeo";
import { editorialSamples } from "@/lib/workflowSamples";

// Public catalogue pages observed in the technical crawl, not arbitrary IDs
// or private run receipts. Keep this explicit list independent of live prices.
const workflowSlugs = [
  "exchange-listing-submission-pack", "token-listing-pack", "airdrop-bounty-builder",
  "kol-telegram-campaign-builder", "token-risk-report-pro", "token-risk-report",
  "crypto-campaign-builder", "acp-referral-earnings-playbook",
  "starlink-install-intake", "starlink-standard", "starlink-roof",
  "starlink-business", "starlink-network", "starlink-mobile", "starlink-relocate",
  "starlink-troubleshoot", "it-pc-setup", "it-device-repair", "it-network-home",
  "it-maintenance-visit", "cam-cctv-install", "cam-nvr-config", "cam-maintenance",
  "solar-balcony-install", "solar-panel-service", "panel-other-mount",
  "space-ai-orbit-intake", "space-ai-beyond-orbit", "space-ai-superintel-architecture",
];

export default function sitemap():MetadataRoute.Sitemap{
  const paths=new Set([...publicSitePaths,"/markets", ...workflowSlugs.filter(validWorkflowSlug).map(s=>"/ai/run/"+s),
    ...Object.keys(editorialSamples).filter(s=>workflowSlugs.includes(s)).map(s=>"/sample-reports/"+s)]);
  const base=process.env.NEXT_PUBLIC_SITE_URL||SITE_URL;
  return [...paths].map(path=>({url:new URL(path,base).href}));
}
