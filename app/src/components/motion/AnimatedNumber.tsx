"use client";

import { animate, useReducedMotion } from "framer-motion";
import { useEffect, useRef } from "react";

import { brl, brlK, int, num, pct } from "@/lib/format";

import { duracaoNoOrcamento } from "./orcamento";
import { DURACAO_NUMERO, EASE_RAPIDO } from "./tokens";

const FORMATOS = {
  int: (v: number) => int(v),
  num1: (v: number) => num(v, 1),
  brl: (v: number) => brl(v),
  brlK: (v: number) => brlK(v),
  pct: (v: number) => pct(v),
  score: (v: number) => String(Math.floor(v)),
} as const;

export type FormatoNumero = keyof typeof FORMATOS;

/**
 * Número com contagem suave (≤ 250 ms) quando o valor muda (filtro, slider, simulador).
 * Se o valor veio do servidor após um filtro, a contagem usa só o que resta do orçamento de 250 ms do clique.
 * O primeiro render (SSR) já mostra o valor final: sem flash nem divergência de hidratação.
 * A contagem escreve direto no nó de texto, sem re-render do React a cada quadro.
 */
export function AnimatedNumber({ value, format = "int", className = "" }: { value: number; format?: FormatoNumero; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const exibido = useRef(value);
  const reduzir = useReducedMotion();
  const fmt = FORMATOS[format];

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const de = exibido.current;
    if (reduzir || de === value) {
      exibido.current = value;
      el.textContent = fmt(value);
      return;
    }
    const ctrl = animate(de, value, {
      duration: duracaoNoOrcamento(DURACAO_NUMERO),
      ease: EASE_RAPIDO,
      onUpdate: (v) => {
        exibido.current = v;
        el.textContent = fmt(v);
      },
      onComplete: () => {
        exibido.current = value;
        el.textContent = fmt(value);
      },
    });
    return () => ctrl.stop();
  }, [value, fmt, reduzir]);

  return (
    <span ref={ref} className={`tabular ${className}`}>
      {fmt(value)}
    </span>
  );
}
