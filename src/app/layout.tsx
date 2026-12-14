import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Bytecode Developers | Customer Support Inbox",
  description: "Manage customer conversations across your support channels.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
