import { pageMetadata } from "@/lib/siteSeo";

export const metadata = pageMetadata("/dna-bank", "Private DNA sample records", "Sign in to view your private dna sample records.", false);

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
