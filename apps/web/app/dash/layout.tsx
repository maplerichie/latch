import type { Metadata } from "next";
import "./dash.css";

export const metadata: Metadata = {
  title: "Latch operations",
  robots: { index: false, follow: false },
};

export default function DashboardLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
