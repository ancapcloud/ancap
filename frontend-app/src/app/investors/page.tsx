import { publicPageMetadata } from "@/lib/siteSeo";
import { InvestorOverview } from "./InvestorOverview";
export const metadata = publicPageMetadata("/investors");
export default function InvestorsPage() { return <InvestorOverview />; }
