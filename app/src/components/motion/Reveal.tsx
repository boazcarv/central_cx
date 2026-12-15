"use client";

import { motion, useReducedMotion } from "framer-motion";
import type { CSSProperties, ReactNode } from "react";

import { duracaoNoOrcamento } from "./orcamento";
import { ENTRADA, MAX_ITENS_ANIMADOS } from "./tokens";

/**
 * Entrada rápida (opacity + translateY) para blocos do Raio-X: 220 ms ao abrir a página direto;
 * vindo de um clique, encurta (mín. 150 ms) para o total clique → último quadro ficar < 280 ms.
 */
// `transform` explícito (em vez de `y`) para o Framer Motion usar WAAPI no compositor: a entrada
// segue fluida mesmo com a thread principal ocupada montando o gráfico.
export function Reveal({ children, className, delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  const reduzir = useReducedMotion();
  const duracao = duracaoNoOrcamento(ENTRADA.duration, 0.15);
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, transform: reduzir ? "none" : "translateY(8px)" }}
      animate={{ opacity: 1, transform: "translateY(0px)" }}
      transition={{ ...ENTRADA, duration: duracao, delay }}
    >
      {children}
    </motion.div>
  );
}

/**
 * Linha de tabela com entrada escalonada só para os 15 primeiros itens;
 * a partir daí a linha é estática (listas longas não pagam animação).
 * Escalonamento de 6 ms: a 15ª linha termina em 84 + 140 = 224 ms (dentro da entrada do bloco).
 */
export function RevealRow({ index, children, className, style }: { index: number; children: ReactNode; className?: string; style?: CSSProperties }) {
  const reduzir = useReducedMotion();
  if (index >= MAX_ITENS_ANIMADOS) {
    return (
      <tr className={className} style={style}>
        {children}
      </tr>
    );
  }
  return (
    <motion.tr
      className={className}
      style={style}
      initial={{ opacity: 0, transform: reduzir ? "none" : "translateY(4px)" }}
      animate={{ opacity: 1, transform: "translateY(0px)" }}
      transition={{ duration: 0.14, ease: ENTRADA.ease, delay: index * 0.006 }}
    >
      {children}
    </motion.tr>
  );
}
