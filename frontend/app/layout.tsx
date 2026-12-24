import "./style.css";
import type { Metadata } from "next";
export const metadata: Metadata = {
  title: "SupportOps · Order support",
  description: "Customer order support and manager review",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
