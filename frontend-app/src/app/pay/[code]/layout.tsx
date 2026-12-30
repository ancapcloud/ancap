import { pageMetadata } from "@/lib/siteSeo";

// Keep individual payment-link codes and merchant-supplied content out of metadata.
export const metadata = pageMetadata("/pay", "Payment link checkout", "Review a shared payment link and sign in to continue.", false);

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
