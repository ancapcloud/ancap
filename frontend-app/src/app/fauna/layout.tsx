import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/fauna");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
