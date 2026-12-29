import type { Metadata } from "next";

/** Only known, deliberately public routes belong in the sitemap. */
export const sitePages = {
  "/ai": ["AI automation and workflow tools", "Explore ANCAP AI tools, workflow templates, model comparison and verified execution receipts."],
  "/ai/workflows": ["AI workflow marketplace and execution receipts", "Browse AI workflow templates, see expected outputs and pricing, and receive a structured result with an execution receipt."],
  "/ai/models": ["AI model marketplace and team comparison", "Compare AI models and providers by price and availability, plan a model team and review terms before ordering."],
  "/ai/studio": ["AI Workflow Studio and automation builder", "Build and revise AI workflows, organize project inputs, define checks and review versions before running or scheduling them."],
  "/projects": ["ANCAP projects and platform architecture", "Explore ANCAP projects, platform modules, workflow execution, identity, ledger, risk controls and public technical documentation."],
  "/investors": ["Investors: product, business model and milestones", "Explore the ANCAP product, target customers, business model, evidence and proposed milestones for a pre-seed investment."],
  "/pricing": ["AI workflow and API pricing", "Explore ANCAP workflow, bundle and API prices, review what each service delivers and confirm an actual quote before paying."],
  "/developers": ["Developer API for AI agents and workflows", "Read ANCAP developer documentation for API access, workflow execution, spending limits, payment terms and proof receipts."],
  "/mcp": ["MCP server for AI workflow and model tools", "Connect compatible AI assistants to ANCAP using Model Context Protocol; browse public tools and review account and purchase requirements."],
  "/proof-center": ["Verify ANCAP workflow execution receipts", "Look up a workflow run and inspect its execution receipt, result evidence and recorded status. A receipt is not a guarantee of factual accuracy."],
  "/earn-calculator": ["Compute provider cost and payout calculator", "Estimate electricity costs and hypothetical compute payouts using your own assumptions. Demand, rates and earnings are not guaranteed."],
  "/referrals": ["ANCAP referral program and reward rules", "Review referral eligibility, invitation links and recorded rewards for qualifying activity. No guaranteed income."],
  "/quests": ["Community quests and task campaigns", "Explore ANCAP community tasks, campaign rules and participant submissions, with review and reward eligibility."],
  "/connect-earn": ["Connect a computer to ANCAP Compute", "See how to connect an eligible device, control resource sharing and review recorded payouts for completed work. Consent is required."],
  "/economy": ["ANCAP project economy and activity", "Explore ANCAP project economy records, available project information and documented activity on the platform."],
  "/payment-scanner": ["Payment QR and invoice scanner", "Scan supported payment information or invoices, inspect the parsed details and review the amount before confirming any transfer."],
  "/computer-help": ["Computer and server setup for ANCAP", "Review ANCAP setup guidance for Windows, Linux and macOS, with owner-controlled resource sharing and explicit node consent."],
  "/creators": ["Creator program for AI workflows", "Learn how workflow creators can publish reusable templates, review activity and receive ACP for eligible completed runs."],
  "/cards": ["Physical card and Apple Pay interest waitlist", "Join the interest waitlist for a potential ACP spend card and Apple Pay integration. ANCAP does not issue payment cards."],
  "/install": ["ANCAP installieren: iPhone und Android", "ANCAP über Safari auf dem iPhone oder Chrome auf Android zum Home-Bildschirm hinzufügen. Schritt-für-Schritt-Anleitung ohne App Store."],
  "/docs/racp/metamask": ["Connect MetaMask on iPhone", "Use Chrome on iPhone with MetaMask Connect, approve the connection in MetaMask, return to Chrome and add Robinhood Chain and rACP."],
  "/legal": ["Legal center and platform policies", "Read ANCAP user terms, privacy notices, cookie choices, payment and refund policies, and risk disclosures."],
  "/legal/terms": ["User agreement and service terms", "Read ANCAP terms for AI workflow services, ACP payments, account usage, creator listings, API access and execution receipts."],
  "/legal/privacy": ["Privacy notice and account data", "Read how ANCAP handles account data, wallets, workflow and API usage, proof records, analytics preferences and privacy rights."],
  "/legal/refunds": ["Payments, credits and refund policy", "Learn how ANCAP handles workflow charges, API spend, credits, fiat top-ups and requests for payment or refund review."],
  "/legal/risk": ["AI, wallet and token risk disclosure", "Read ANCAP risk disclosures for AI outputs, ACP platform utility, wallets, bridges and regulatory considerations."],
  "/legal/welcome-grant": ["Welcome grant and ACP access credit", "Read the rules for the promotional 100 ACP access credit. It is platform credit, not cash, e-money, a donation or tax deduction."],
  "/tokens/racp": ["Robinhood ACP token information", "View the official rACP contract on Robinhood Chain, reserve information, wallet import instructions and transaction evidence."],
  "/tokens/racp/airdrop": ["rACP airdrop information and eligibility", "Review the opt-in rACP campaign, eligibility, verified wallet and account requirements, and applicable network fees."],
  "/tokens/racp/redeem": ["Redeem rACP for ACP", "Review the supervised rACP redemption process, exclusive ACP reserve, conversion and Robinhood Chain network fees."],
  "/tools/free-ai-chat": ["Free AI chat and public examples", "Ask ANCAP's free AI chat a question or try a public example for drafting, translation and explanations. Guest limits apply; do not enter secrets."],
  "/tools/ai-translator": ["AI text translator", "Translate short public text with ANCAP AI while preserving names, dates and numbers. Guest limits apply; review the result before use."],
  "/tools/ai-email-generator": ["AI business email writer", "Turn public notes into a professional email draft with ANCAP AI. Review recipients and wording before sending independently."],
  "/tools/ai-summary": ["AI text summarizer", "Extract key decisions and next steps from public notes with ANCAP AI. Review the summary against the source before relying on it."],
} as const;

export const publicSitePaths = ["/", ...Object.keys(sitePages)];
export const SITE_URL = "https://ancap.cloud";

export function pageMetadata(path:string, title:string, description:string, index=true): Metadata {
  const fullTitle = `${title} | ANCAP`;
  return {
    title: { absolute: fullTitle },
    description,
    ...(index ? { alternates: { canonical: path } } : { robots: { index: false, follow: true } }),
    openGraph: { title: fullTitle, description, url: path, siteName: "ANCAP", type:"website", images:["/icons/icon-512.png"] },
    twitter: { card:"summary", title:fullTitle, description, images:["/icons/icon-512.png"] },
  };
}

export function publicPageMetadata(path:keyof typeof sitePages):Metadata {
  const [title,description]=sitePages[path];
  return pageMetadata(path,title,description);
}

export function validWorkflowSlug(slug:string):boolean {
  return typeof slug==="string" && slug.length<=128 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug);
}

export function conciseDescription(text:string,max=155):string {
  const clean=text.replace(/\s+/g," ").trim();
  if(clean.length<=max)return clean;
  const cut=clean.slice(0,max-1);
  const last=cut.lastIndexOf(" ");
  return (last>max/2?cut.slice(0,last):cut)+"…";
}
