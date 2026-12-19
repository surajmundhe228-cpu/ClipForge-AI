import type { Metadata, Viewport } from "next";
import "./globals.css";
import { SiteHeader } from "@/components/site-header";

export const metadata: Metadata = {
  title: "ClipForge AI — Turn long videos into short clips, locally",
  description:
    "ClipForge AI analyzes your video on your own computer, finds the strongest moments and edits them into vertical HD clips with animated captions.",
};

export const viewport: Viewport = {
  themeColor: "#08080c",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
          <div className="absolute -top-40 left-1/2 h-[520px] w-[820px] -translate-x-1/2 rounded-full bg-violet-600/10 blur-[120px]" />
          <div
            className="absolute inset-0 opacity-[0.035]"
            style={{
              backgroundImage:
                "linear-gradient(rgba(255,255,255,0.6) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.6) 1px, transparent 1px)",
              backgroundSize: "64px 64px",
              maskImage: "radial-gradient(ellipse 70% 50% at 50% 0%, #000 30%, transparent 100%)",
              WebkitMaskImage: "radial-gradient(ellipse 70% 50% at 50% 0%, #000 30%, transparent 100%)",
            }}
          />
        </div>
        <SiteHeader />
        <main className="mx-auto w-full max-w-[1240px] px-4 pb-20 pt-7 sm:px-6 lg:px-8">{children}</main>
        <footer className="border-t border-white/[0.06] py-7">
          <div className="mx-auto flex max-w-[1240px] flex-col items-center justify-between gap-2 px-4 text-xs text-zinc-500 sm:flex-row sm:px-6 lg:px-8">
            <span>ClipForge AI · Runs locally on your computer · No account, no upload to a cloud</span>
            <span>Heuristic scores rank moments. They do not guarantee virality.</span>
          </div>
        </footer>
      </body>
    </html>
  );
}
