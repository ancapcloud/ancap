import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/quantum-sim");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
