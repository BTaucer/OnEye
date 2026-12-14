"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/admin", label: "Pregled" },
  { href: "/admin/sadrzaj", label: "Sadržaj" },
  { href: "/admin/izazovi", label: "Izazovi" },
  { href: "/admin/korisnici", label: "Korisnici" },
  { href: "/admin/analitika", label: "Analitika" },
];

export function AdminNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="Administracija" className="border-b border-navy-500 bg-navy-700">
      <ul className="flex gap-1 overflow-x-auto px-2">
        {links.map((l) => {
          const active = l.href === "/admin" ? pathname === "/admin" : pathname.startsWith(l.href);
          return (
            <li key={l.href}>
              <Link
                href={l.href}
                aria-current={active ? "page" : undefined}
                className={`inline-flex min-h-12 items-center whitespace-nowrap border-b-4 px-3 font-semibold ${
                  active ? "border-yellow text-yellow" : "border-transparent text-ink hover:text-teal-300"
                }`}
              >
                {l.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
