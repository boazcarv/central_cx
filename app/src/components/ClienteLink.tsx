"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ComponentProps } from "react";

import { marcarInteracao } from "./motion/orcamento";

/**
 * Link para o Raio-X que pré-carrega a rota completa (RSC) ao passar o mouse / focar / tocar.
 * Rotas dinâmicas sem loading.js não são pré-carregadas pelo <Link> padrão; aqui o clique
 * encontra os dados já no cache e a entrada de 220 ms começa imediatamente.
 */
export function ClienteLink({ href, onClick, ...props }: ComponentProps<typeof Link> & { href: string }) {
  const router = useRouter();
  const pre = () => router.prefetch(href, { kind: "full" });
  return (
    <Link
      href={href}
      prefetch={false}
      onPointerEnter={pre}
      onFocus={pre}
      onTouchStart={pre}
      onClick={(e) => {
        marcarInteracao();
        onClick?.(e);
      }}
      {...props}
    />
  );
}
