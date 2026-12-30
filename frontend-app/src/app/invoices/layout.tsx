import { pageMetadata } from "@/lib/siteSeo";

export const metadata = pageMetadata("/invoices", "Create an invoice", "Sign in to create and review invoices in your own account.", false);

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
