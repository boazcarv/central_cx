"use client";

import { LayoutGroup, motion } from "framer-motion";
import { ClipboardList, LayoutDashboard } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { marcarInteracao } from "../motion/orcamento";
import { TRANSICAO } from "../motion/tokens";

/**
 * Abas da visão operacional; o indicador usa `layoutId` (200 ms, transform).
 * `extra` entra logo abaixo dos itens, no mesmo ritmo da lista (ex.: "Importar .xlsx").
 */
export function NavOperacao({ admin, extra }: { admin: boolean; extra?: ReactNode }) {
  const pathname = usePathname();
  const itens = [
    { href: "/operacao", label: "Fila do dia", icon: ClipboardList, ativo: pathname.startsWith("/operacao") },
    ...(admin ? [{ href: "/admin", label: "Painel executivo", icon: LayoutDashboard, ativo: false }] : []),
  ];
  return (
    <LayoutGroup id="nav-operacao">
      <div className="flex min-w-0 flex-col gap-1">
        <nav className="flex min-w-0 flex-row gap-1 overflow-x-auto lg:flex-col lg:overflow-visible" aria-label="Navegação da operação">
          {itens.map(({ href, label, icon: Icon, ativo }) => (
            <Link
              key={href}
              href={href}
              prefetch={true}
              onClick={marcarInteracao}
              aria-current={ativo ? "page" : undefined}
              className={`relative flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm transition-colors ${
                ativo ? "font-medium text-ink" : "text-ink-2 hover:bg-white/5 hover:text-ink"
              }`}
            >
              {ativo && <motion.span layoutId="nav-op-ativo" transition={TRANSICAO} className="absolute inset-0 rounded-lg border border-white/10 bg-surface-2" aria-hidden />}
              <Icon size={16} className="relative" aria-hidden />
              <span className="relative">{label}</span>
            </Link>
          ))}
        </nav>
        {extra}
      </div>
    </LayoutGroup>
  );
}
