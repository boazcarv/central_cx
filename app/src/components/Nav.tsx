"use client";

import { LayoutGroup, motion } from "framer-motion";
import { ClipboardList, LayoutDashboard, Network, ScanSearch, UsersRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { marcarInteracao } from "./motion/orcamento";
import { TRANSICAO } from "./motion/tokens";

const ITENS = [
  { href: "/admin", label: "Painel Executivo", icon: LayoutDashboard, match: (p: string) => p === "/admin" },
  { href: "/admin/fila", label: "Fila de Ação", icon: ClipboardList, match: (p: string) => p.startsWith("/admin/fila") },
  { href: "/admin/clientes", label: "Raio-X do Cliente", icon: ScanSearch, match: (p: string) => p.startsWith("/admin/clientes") },
  { href: "/admin/arquitetura", label: "Arquitetura & Integração", icon: Network, match: (p: string) => p.startsWith("/admin/arquitetura") },
  { href: "/operacao", label: "Visão Operacional", icon: UsersRound, match: (p: string) => p.startsWith("/operacao") },
];

/**
 * Navegação com indicador compartilhado (`layoutId`, 200 ms, transform na GPU).
 * O indicador se move no clique (estado otimista), sem esperar a resposta do servidor.
 */
export function Nav() {
  const pathname = usePathname();
  const [clique, setClique] = useState<{ href: string; de: string } | null>(null);
  // O clique só vale enquanto a rota ainda não mudou; depois manda o pathname.
  const alvo = clique && clique.de === pathname ? clique.href : null;
  return (
    <LayoutGroup id="nav">
      <nav className="flex flex-row gap-1 overflow-x-auto lg:flex-col">
        {ITENS.map(({ href, label, icon: Icon, match }) => {
          const ativo = alvo ? alvo === href : match(pathname);
          return (
            <Link
              key={href}
              href={href}
              prefetch={true}
              onClick={() => {
                marcarInteracao();
                setClique({ href, de: pathname });
              }}
              aria-current={ativo ? "page" : undefined}
              className={`relative flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm transition-colors ${
                ativo ? "font-medium text-ink" : "text-ink-2 hover:bg-white/5 hover:text-ink"
              }`}
            >
              {ativo && <motion.span layoutId="nav-ativo" transition={TRANSICAO} className="absolute inset-0 rounded-lg border border-white/10 bg-surface-2" aria-hidden />}
              <Icon size={16} aria-hidden className="relative" />
              <span className="relative">{label}</span>
            </Link>
          );
        })}
      </nav>
    </LayoutGroup>
  );
}
