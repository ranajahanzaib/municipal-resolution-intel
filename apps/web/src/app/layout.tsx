import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Resolution Intelligence | Understanding how cities respond",
  description: "A research observatory for municipal resolution language.",
};
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
