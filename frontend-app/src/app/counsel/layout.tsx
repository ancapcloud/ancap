import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/counsel");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
