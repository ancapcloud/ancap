import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/token-snapshot");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
