"use client";

import { LayoutGroup, motion } from "framer-motion";
import { ClipboardList, LayoutDashboard } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { marcarInteracao } from "../motion/orcamento";
import { TRANSICAO } from "../motion/tokens";

/** Abas da visão operacional; o indicador usa `layoutId` (200 ms, transform). */
export function NavOperacao({ admin }: { admin: boolean }) {
  const pathname = usePathname();
  const itens = [
    { href: "/operacao", label: "Fila do dia", icon: ClipboardList, ativo: pathname.startsWith("/operacao") },
    ...(admin ? [{ href: "/", label: "Painel executivo", icon: LayoutDashboard, ativo: false }] : []),
  ];
  return (
    <LayoutGroup id="nav-operacao">
      <nav className="flex min-w-0 gap-1 overflow-x-auto lg:flex-col lg:overflow-visible" aria-label="Navegação da operação">
        {itens.map(({ href, label, icon: Icon, ativo }) => (
          <Link
            key={href}
            href={href}
            prefetch={true}
            onClick={marcarInteracao}
            aria-current={ativo ? "page" : undefined}
            className={`relative flex shrink-0 items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors ${
              ativo ? "operacao-nav-link-active font-medium" : "operacao-nav-link"
            }`}
          >
            {ativo && <motion.span layoutId="nav-op-ativo" transition={TRANSICAO} className="operacao-nav-active-bg absolute inset-0 rounded-xl" aria-hidden />}
            <Icon size={16} className="relative" aria-hidden />
            <span className="relative">{label}</span>
          </Link>
        ))}
      </nav>
    </LayoutGroup>
  );
}
