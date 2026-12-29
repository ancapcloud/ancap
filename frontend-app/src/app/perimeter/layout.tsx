import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/perimeter");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
