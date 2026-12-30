import { pageMetadata } from "@/lib/siteSeo";

export const metadata = pageMetadata("/pay/create", "Create a payment link", "Sign in to create a payment link in your own account.", false);

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
