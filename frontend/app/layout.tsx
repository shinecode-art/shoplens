import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ShopLens: see what your shop is really selling",
  description: "Upload a sales file, see clear charts, and ask questions in your own words.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
