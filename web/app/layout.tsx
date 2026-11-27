import type { Metadata } from "next";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";
import { Toasts } from "@/components/ui";

export const metadata: Metadata = {
  title: "Shortcut Clips",
  description: "Turn a YouTube link into ready-to-post Shorts, locally.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        {/* eslint-disable-next-line @next/next/no-page-custom-font */}
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Montserrat:wght@800&family=Bebas+Neue&family=Anton&family=Poppins:wght@700&family=Permanent+Marker&display=swap"
        />
      </head>
      <body className="flex h-dvh overflow-hidden">
        <Sidebar />
        <main className="min-w-0 flex-1 overflow-y-auto">{children}</main>
        <Toasts />
      </body>
    </html>
  );
}
