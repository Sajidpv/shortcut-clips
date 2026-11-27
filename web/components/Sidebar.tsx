"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useSetupStore } from "@/lib/setupStore";
import { Scissors, Plus, FolderOpen, Download, Palette, Library, Settings, Wrench, Menu, X } from "lucide-react";

const NAV = [
  { href: "/", label: "New clip", icon: Plus },
  { href: "/projects", label: "Projects", icon: FolderOpen },
  { href: "/exports", label: "Exports", icon: Download },
  { href: "/brand", label: "Brand kit", icon: Palette },
  { href: "/library", label: "Library", icon: Library },
  { href: "/setup", label: "Setup", icon: Wrench },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [lastPath, setLastPath] = useState(path);
  if (lastPath !== path) { setLastPath(path); setOpen(false); }
  const setup = useSetupStore((s) => s.setup);
  const refresh = useSetupStore((s) => s.refresh);
  useEffect(() => { void refresh(); }, [refresh, path]);
  const blocking = !!setup && !setup.can_start;
  useEffect(() => {
    if (!blocking || path !== "/") return;
    try { if (localStorage.getItem("sc_setup_seen")) return; localStorage.setItem("sc_setup_seen", "1"); } catch { return; }
    router.replace("/setup");
  }, [blocking, path, router]);
  const active = (h: string) => (h === "/" ? path === "/" : path.startsWith(h) || (h === "/projects" && path.startsWith("/clips")));
  return (
    <>
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-line bg-surface px-3 sm:hidden">
        <button onClick={() => setOpen(true)} aria-label="Open menu" aria-expanded={open} data-testid="hamburger" className="grid h-11 w-11 place-items-center rounded-lg text-fg hover:bg-surface2"><Menu size={20} /></button>
        <Link href="/" className="flex items-center gap-2 font-bold"><span className="grid h-7 w-7 place-items-center rounded-lg bg-accent text-ink"><Scissors size={15} strokeWidth={2.5} /></span>Shortcut <span className="-ml-1.5 text-accent">Clips</span></Link>
        {blocking && <span className="ml-auto h-2.5 w-2.5 rounded-full bg-danger" aria-label="Setup needed" />}
      </header>
      {open && <div className="fixed inset-0 z-40 bg-black/60 sm:hidden" onClick={() => setOpen(false)} aria-hidden />}
      <aside data-testid="sidebar" className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col overflow-y-auto border-r border-line bg-surface transition-transform sm:static sm:z-auto sm:h-full sm:w-16 sm:shrink-0 sm:translate-x-0 lg:w-56 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex items-center justify-between pr-2">
          <Link href="/" className="flex items-center gap-2 px-4 py-5" aria-label="Shortcut Clips home">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent text-ink"><Scissors size={18} strokeWidth={2.5} /></span>
            <span className="text-[15px] font-bold tracking-tight sm:hidden lg:block">Shortcut <span className="text-accent">Clips</span></span>
          </Link>
          <button onClick={() => setOpen(false)} aria-label="Close menu" className="grid h-11 w-11 place-items-center rounded-lg text-muted sm:hidden"><X size={18} /></button>
        </div>
        <nav className="flex flex-col gap-1 px-2" aria-label="Main">
          {NAV.map(({ href, label, icon: I }) => (
            <Link key={href} href={href} aria-current={active(href) ? "page" : undefined} title={label}
              className={`flex min-h-11 items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${active(href) ? "bg-surface2 text-accent" : "text-muted hover:bg-surface2 hover:text-fg"}`}>
              <span className="relative"><I size={18} />{href === "/setup" && blocking && <span data-testid="setup-dot" aria-label="Setup needed" className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-danger ring-2 ring-surface" />}</span><span className="sm:hidden lg:block">{label}</span>
            </Link>
          ))}
        </nav>
        <p className="mt-auto px-4 py-4 text-xs text-muted sm:hidden lg:block">Runs locally on your machine.</p>
      </aside>
    </>
  );
}
