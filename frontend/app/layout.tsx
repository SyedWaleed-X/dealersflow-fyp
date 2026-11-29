import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";
import Aurora from "@/components/Aurora";
import { SystemProvider } from "@/components/SystemProvider";
import TopBar from "@/components/TopBar";
import Link from "next/link";
import { CURRENT_WEEK, TOTAL_WEEKS } from "@/lib/sections";
import "./globals.css";

// next/font downloads these once at build/dev time and serves them from our own origin:
// no request to Google from the browser, no layout shift
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const grotesk = Space_Grotesk({ subsets: ["latin"], variable: "--font-grotesk", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: "DealersFlow.AI",
  description: "WhatsApp-first real estate CRM for Lahore dealers",
};

export const viewport: Viewport = { themeColor: "#04070b", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${grotesk.variable} ${mono.variable}`}>
      <body className="min-h-dvh font-sans antialiased" data-app="dealersflow">
        <Aurora />
        <SystemProvider>
          <TopBar />
          <main className="mx-auto max-w-7xl px-4 pt-8 pb-16 md:px-8 md:pt-14">{children}</main>
        </SystemProvider>
        <footer className="mx-auto flex max-w-7xl flex-wrap justify-between gap-2 border-t border-line px-4 py-6 font-mono text-[11px] text-muted md:px-8">
          <span>
            DealersFlow.AI · GIFT University FYP ·{" "}
            <Link href="/design" className="underline decoration-line-strong underline-offset-4 hover:text-text">
              design system
            </Link>
          </span>
          <span>
            build {String(CURRENT_WEEK).padStart(2, "0")} / {TOTAL_WEEKS} · nothing is sent without the dealer
          </span>
        </footer>
      </body>
    </html>
  );
}
