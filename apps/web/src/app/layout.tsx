import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Neural Observatory",
  description: "Evidence-backed architecture graphs of AI/ML repositories.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="flex h-screen flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-white focus:p-2">
          Skip to content
        </a>
        <header className="flex items-center gap-4 border-b border-stone-300 bg-stone-900 px-4 py-2 text-stone-50">
          <Link href="/" className="font-semibold tracking-tight">
            Neural Observatory
          </Link>
          <span className="text-xs text-stone-300">local · read-only graph viewer</span>
        </header>
        <Providers>
          <main id="main" className="min-h-0 flex-1">
            {children}
          </main>
        </Providers>
      </body>
    </html>
  );
}
