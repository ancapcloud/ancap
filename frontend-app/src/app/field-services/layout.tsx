import { publicPageMetadata } from "@/lib/siteSeo";

export const metadata = publicPageMetadata("/field-services");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
