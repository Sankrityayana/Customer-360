import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Customer 360",
  description: "Service and dispute management. Synthetic data only.",
};

// Typed explicitly rather than through Next's generated LayoutProps: that type only exists
// after a build, so `tsc --noEmit` in CI would fail on a clean checkout.
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
