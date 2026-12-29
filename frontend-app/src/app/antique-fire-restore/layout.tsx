import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/antique-fire-restore");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
