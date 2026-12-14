"use client";

import { ClipboardList, LayoutDashboard, Network, ScanSearch } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const ITENS = [
  { href: "/", label: "Painel Executivo", icon: LayoutDashboard, match: (p: string) => p === "/" },
  { href: "/fila", label: "Fila de Ação (CS)", icon: ClipboardList, match: (p: string) => p.startsWith("/fila") },
  { href: "/clientes", label: "Raio-X do Cliente", icon: ScanSearch, match: (p: string) => p.startsWith("/clientes") },
  { href: "/arquitetura", label: "Arquitetura & Integração", icon: Network, match: (p: string) => p.startsWith("/arquitetura") },
];

export function Nav() {
  const pathname = usePathname();
  return (
    <nav className="flex flex-row gap-1 overflow-x-auto lg:flex-col">
      {ITENS.map(({ href, label, icon: Icon, match }) => {
        const ativo = match(pathname);
        return (
          <Link
            key={href}
            href={href}
            aria-current={ativo ? "page" : undefined}
            className={`flex items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm transition-colors ${
              ativo ? "bg-surface-2 font-medium text-ink" : "text-ink-2 hover:bg-surface-2 hover:text-ink"
            }`}
          >
            <Icon size={16} aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
