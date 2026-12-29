import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/humanitarian");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
