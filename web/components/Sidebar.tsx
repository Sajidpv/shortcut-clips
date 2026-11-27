"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Scissors, Plus, FolderOpen, Download, Palette, Library, Settings } from "lucide-react";

const NAV = [
  { href: "/", label: "New clip", icon: Plus },
  { href: "/projects", label: "Projects", icon: FolderOpen },
  { href: "/exports", label: "Exports", icon: Download },
  { href: "/brand", label: "Brand kit", icon: Palette },
  { href: "/library", label: "Library", icon: Library },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const path = usePathname();
  const active = (h: string) => (h === "/" ? path === "/" : path.startsWith(h) || (h === "/projects" && path.startsWith("/clips")));
  return (
    <aside className="flex h-full w-16 overflow-y-auto shrink-0 flex-col border-r border-line bg-surface md:w-56">
      <Link href="/" className="flex items-center gap-2 px-4 py-5" aria-label="Shortcut Clips home">
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent text-ink"><Scissors size={18} strokeWidth={2.5} /></span>
        <span className="hidden text-[15px] font-bold tracking-tight md:block">Shortcut <span className="text-accent">Clips</span></span>
      </Link>
      <nav className="flex flex-col gap-1 px-2" aria-label="Main">
        {NAV.map(({ href, label, icon: I }) => (
          <Link key={href} href={href} aria-current={active(href) ? "page" : undefined}
            className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${active(href) ? "bg-surface2 text-accent" : "text-muted hover:bg-surface2 hover:text-fg"}`}>
            <I size={18} /><span className="hidden md:block">{label}</span>
          </Link>
        ))}
      </nav>
      <p className="mt-auto hidden px-4 py-4 text-xs text-muted md:block">Runs locally on your machine.</p>
    </aside>
  );
}
