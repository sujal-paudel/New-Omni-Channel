import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Omni Channel",
  description: "Unified customer conversations",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>{children}</body>
    </html>
  );
}
