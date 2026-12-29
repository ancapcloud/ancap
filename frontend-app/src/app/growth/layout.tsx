import { pageMetadata } from "@/lib/siteSeo";

export const metadata = pageMetadata("/growth", "Growth analytics dashboard", "Sign in to view your growth analytics dashboard.", false);

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
