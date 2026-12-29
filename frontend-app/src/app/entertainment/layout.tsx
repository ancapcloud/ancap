import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/entertainment");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
