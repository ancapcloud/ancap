import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/tech");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
