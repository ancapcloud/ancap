import { publicPageMetadata } from "@/lib/siteSeo";
import { DevelopersContent } from "./DevelopersContent";

export const metadata = publicPageMetadata("/developers");

export default function DevelopersPage() {
  return <DevelopersContent />;
}
