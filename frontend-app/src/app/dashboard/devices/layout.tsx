import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Connected devices and AI · ANCAP",
  description: "Signed-in cabinet list of stored computers, compute nodes, and connected AI.",
  alternates: { canonical: "/dashboard/devices" },
  robots: { index: false, follow: false },
};

export default function DashboardDevicesLayout({ children }: { children: React.ReactNode }) {
  return children;
}
