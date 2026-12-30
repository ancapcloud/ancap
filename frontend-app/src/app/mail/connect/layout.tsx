import { pageMetadata } from "@/lib/siteSeo";

export const metadata = pageMetadata("/mail/connect", "Connect a mail account", "Account connection and configuration for mail providers.", false);

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
