import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Dashboard · ANCAP",
  description:
    "Your ANCAP overview: live compute network capacity, agents, strategies, runs, and grouped module links.",
  robots: { index: false, follow: false },
};

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children;
}
