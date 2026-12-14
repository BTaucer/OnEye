"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";
import { useMe } from "@/lib/auth";
import { Logo } from "./Logo";

const tabs = [
  { href: "/pocetna", label: "Početna", icon: "⌂" },
  { href: "/poredak", label: "Poredak", icon: "★" },
  { href: "/profil", label: "Profil", icon: "☺" },
];

/** Top brand bar + bottom tab bar (mobile). Renders nothing for guests. */
function NavbarInner() {
  const { me } = useMe();
  const pathname = usePathname();
  if (!me) return null;
  const items = me.is_staff ? [...tabs, { href: "/admin", label: "Admin", icon: "⚙" }] : tabs;
  return (
    <>
      <header className="flex h-14 items-center border-b border-navy-500 bg-navy px-4">
        <Link href="/pocetna" aria-label="OnEye – početna">
          <Logo size={36} withWordmark />
        </Link>
      </header>
      <nav
        aria-label="Glavna navigacija"
        className="fixed bottom-0 left-1/2 z-40 w-full max-w-[430px] -translate-x-1/2 border-t border-navy-500 bg-navy-700 pb-[env(safe-area-inset-bottom)]"
      >
        <ul className="flex">
          {items.map((t) => {
            const active = pathname === t.href || pathname.startsWith(t.href + "/");
            return (
              <li key={t.href} className="flex-1">
                <Link
                  href={t.href}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-16 flex-col items-center justify-center gap-0.5 text-sm font-semibold ${
                    active ? "text-yellow" : "text-ink"
                  }`}
                >
                  <span aria-hidden="true" className="text-xl leading-none">
                    {t.icon}
                  </span>
                  <span className={active ? "border-b-2 border-yellow" : "border-b-2 border-transparent"}>
                    {t.label}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </>
  );
}

export function Navbar() {
  return (
    <Suspense fallback={null}>
      <NavbarInner />
    </Suspense>
  );
}
