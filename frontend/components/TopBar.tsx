"use client";

import { Building2, Cpu, LayoutDashboard } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ApiStatus, useSystem } from "@/components/SystemProvider";
import { SECTIONS } from "@/lib/sections";

const ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  ...SECTIONS.map((s) => ({ href: `/${s.slug}`, label: s.label, icon: s.icon })),
];

const DOT: Record<ApiStatus, string> = {
  unset: "bg-muted",
  checking: "bg-amber",
  online: "bg-mint",
  offline: "bg-rose",
};

const LABEL: Record<ApiStatus, string> = {
  unset: "No API",
  checking: "Connecting",
  online: "Live",
  offline: "Offline",
};

export default function TopBar() {
  const path = usePathname();
  const { status, config, gpu } = useSystem();
  const gpuLabel = gpu?.cuda_available
    ? (gpu.device_name ?? "GPU").replace(/^NVIDIA (GeForce )?/, "")
    : gpu
      ? "CPU only"
      : null;

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-ink/55 backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3 md:px-8 lg:flex-nowrap">
        <Link href="/" className="group flex items-center gap-3" aria-label="DealersFlow.AI home">
          <span className="relative grid size-10 place-items-center rounded-xl border border-mint/40 bg-mint/10 text-mint shadow-glow transition duration-300 group-hover:shadow-glow-lg">
            <Building2 className="size-5" strokeWidth={1.8} />
          </span>
          <span className="leading-none">
            <span className="font-display text-[17px] font-semibold tracking-tight">
              DealersFlow<span className="font-mono text-mint">.AI</span>
            </span>
            <span className="mt-1 block font-mono text-[9.5px] tracking-[0.22em] text-muted uppercase">
              Real estate multi-agent CRM
            </span>
          </span>
        </Link>

        <div className="ml-auto flex shrink-0 items-center gap-2 lg:order-last lg:ml-0">
          <Pill>
            <span className="relative flex size-2">
              {status === "online" && (
                <span className="absolute inline-flex size-full animate-ping-slow rounded-full bg-mint opacity-60" />
              )}
              <span className={`relative inline-flex size-2 rounded-full ${DOT[status]}`} />
            </span>
            {LABEL[status]}
          </Pill>
          {gpuLabel && (
            <Pill className="hidden sm:inline-flex lg:hidden 2xl:inline-flex">
              <Cpu className="size-3.5 text-mint" />
              {gpuLabel}
            </Pill>
          )}
          {config && <Pill className="uppercase">{config.model_mode}</Pill>}
        </div>

        <nav
          aria-label="Main"
          className="order-last -mx-1 w-full overflow-x-auto px-1 pb-1 [scrollbar-width:none] lg:order-none lg:mx-0 lg:w-auto lg:min-w-0 lg:flex-1 lg:pb-0"
        >
          {/* w-max + mx-auto: centred when it fits, scrolls from the left edge when it doesn't
              (justify-center on an overflowing row clips both ends) */}
          <div className="mx-auto flex w-max gap-1">
          {ITEMS.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-10 shrink-0 items-center gap-2 rounded-full px-3 py-2 text-[13px] font-medium transition-all ${
                  active
                    ? "bg-mint text-ink shadow-glow"
                    : "text-muted hover:bg-white/[0.06] hover:text-text"
                }`}
              >
                <Icon className="size-4" strokeWidth={active ? 2.2 : 1.8} />
                {label}
              </Link>
            );
          })}
          </div>
        </nav>
      </div>
    </header>
  );
}

function Pill({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full border border-line bg-white/[0.04] px-3 py-1.5 font-mono text-[11px] text-text/90 ${className}`}
    >
      {children}
    </span>
  );
}
