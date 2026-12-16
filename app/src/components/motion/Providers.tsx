"use client";

import { MotionConfig } from "framer-motion";
import type { ReactNode } from "react";

import { TRANSICAO } from "./tokens";

/**
 * Configuração global de movimento: respeita "reduzir movimento" do sistema
 * (transform desligado, opacidade mantida) e define a transição padrão rápida (< 280 ms).
 */
export function MotionProviders({ children }: { children: ReactNode }) {
  return (
    <MotionConfig reducedMotion="user" transition={TRANSICAO}>
      {children}
    </MotionConfig>
  );
}
