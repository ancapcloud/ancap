import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/saliva-rx");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
