"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import { History, LayoutDashboard, Settings, Sparkles } from "lucide-react";

const NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard, match: (path: string) => path === "/" },
  {
    href: "/history",
    label: "Processing history",
    icon: History,
    match: (path: string) => path.startsWith("/history") || path.startsWith("/jobs") || path.startsWith("/results") || path.startsWith("/watch"),
  },
  { href: "/settings", label: "Settings", icon: Settings, match: (path: string) => path.startsWith("/settings") },
];

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="group flex items-center gap-2.5" aria-label="ClipForge AI home">
      <span className="relative grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-violet-500 via-indigo-500 to-sky-500 shadow-[0_8px_24px_-8px_rgba(124,92,255,0.9)] transition-transform group-hover:scale-105">
        <Sparkles className="h-[18px] w-[18px] text-white" strokeWidth={2.2} />
      </span>
      {!compact && (
        <span className="flex items-baseline gap-1.5">
          <span className="text-[17px] font-bold tracking-tight text-white">ClipForge</span>
          <span className="rounded-md bg-violet-500/15 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-widest text-violet-300">AI</span>
        </span>
      )}
    </Link>
  );
}

export function SiteHeader() {
  const pathname = usePathname() || "/";
  return (
    <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-[#08080c]/75 backdrop-blur-xl">
      <div className="mx-auto flex h-[64px] max-w-[1240px] items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        <Logo />
        <nav className="flex items-center gap-1 rounded-2xl border border-white/[0.07] bg-white/[0.025] p-1" aria-label="Main navigation">
          {NAV.map((item) => {
            const active = item.match(pathname);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`relative flex items-center gap-1.5 rounded-xl px-2.5 py-2 text-[13px] font-medium transition-colors sm:px-3.5 ${
                  active ? "text-white" : "text-zinc-400 hover:text-zinc-100"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="nav-active"
                    className="absolute inset-0 rounded-xl border border-white/10 bg-white/[0.08] shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
                    transition={{ type: "spring", stiffness: 420, damping: 34 }}
                  />
                )}
                <Icon className="relative h-4 w-4 shrink-0" strokeWidth={2} />
                <span className="relative hidden sm:inline">{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
