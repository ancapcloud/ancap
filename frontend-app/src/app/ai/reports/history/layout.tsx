import { pageMetadata } from "@/lib/siteSeo";

export const metadata = pageMetadata("/ai/reports/history", "My business reports", "Sign in to find your own business report orders.", false);

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
