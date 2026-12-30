import { pageMetadata } from "@/lib/siteSeo";

export const metadata = pageMetadata("/merchant", "Merchant dashboard", "Sign in to review your own merchant payment records.", false);

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
