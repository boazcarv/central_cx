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
      <nav className="flex gap-1">
        {itens.map(({ href, label, icon: Icon, ativo }) => (
          <Link
            key={href}
            href={href}
            prefetch={true}
            onClick={marcarInteracao}
            aria-current={ativo ? "page" : undefined}
            className={`relative flex items-center gap-2 rounded-lg px-3 py-2 text-sm ${ativo ? "font-medium text-ink" : "text-ink-2 hover:text-ink"}`}
          >
            {ativo && <motion.span layoutId="nav-op-ativo" transition={TRANSICAO} className="absolute inset-0 rounded-lg bg-surface-2" aria-hidden />}
            <Icon size={16} className="relative" aria-hidden />
            <span className="relative">{label}</span>
          </Link>
        ))}
      </nav>
    </LayoutGroup>
  );
}
