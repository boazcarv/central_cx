"use client";

import { motion, useReducedMotion, type Variants } from "framer-motion";
import { BellRing, CheckCheck, Clock, RotateCcw } from "lucide-react";
import { useState } from "react";

import type { Setor } from "@/lib/types";

import { DonoTag } from "../ui";

export interface SetorAlerta {
  setor: Setor;
  papel?: string;
  notificado: boolean;
  lider: boolean;
}

/*
 * Orçamento: 4 confirmações com staggerChildren 0,05 s e 0,09 s cada
 * → a última termina em 3 × 0,05 + 0,09 = 0,24 s (< 250 ms).
 */
const lista: Variants = { idle: {}, enviado: { transition: { staggerChildren: 0.05 } } };
const status = (reduzir: boolean | null): Variants => ({
  idle: { opacity: 0, transform: reduzir ? "none" : "scale(0.6)" },
  enviado: { opacity: 1, transform: "scale(1)", transition: { duration: 0.09, ease: "easeOut" } },
});

/** Simula o disparo do alerta multi-setor no Bitrix24 (nenhuma chamada externa é feita). */
export function DisparoAlerta({ setores, prazo }: { setores: SetorAlerta[]; prazo: string }) {
  const reduzir = useReducedMotion();
  const vStatus = status(reduzir);
  const [rodada, setRodada] = useState(0);
  const [hora, setHora] = useState<string | null>(null);
  const enviado = rodada > 0;
  const n = setores.filter((s) => s.notificado).length;

  return (
    <div>
      <motion.ul key={rodada} className="space-y-2.5" variants={lista} initial="idle" animate={enviado ? "enviado" : "idle"}>
        {setores.map((s) => (
          <li key={s.setor} className={`text-xs ${s.notificado ? "" : "opacity-50"}`}>
            <div className="flex items-center gap-2">
              <DonoTag dono={s.setor} />
              {s.lider && <span className="rounded bg-accent/10 px-1.5 py-0.5 text-[11px] font-medium text-accent">líder</span>}
              <span className="relative ml-auto inline-flex h-5 min-w-24 items-center justify-end">
                {!s.notificado ? (
                  <span className="text-ink-2">não acionado</span>
                ) : (
                  <>
                    {!enviado && (
                      <span className="inline-flex items-center gap-1 text-ink-2">
                        <Clock size={12} aria-hidden /> aguardando
                      </span>
                    )}
                    {enviado && (
                      <motion.span
                        variants={vStatus}
                        className="inline-flex origin-right items-center gap-1 rounded-full px-1.5 py-0.5 font-medium"
                        style={{ background: "color-mix(in oklab, var(--st-good) 16%, transparent)" }}
                      >
                        <CheckCheck size={12} style={{ color: "var(--st-good)" }} aria-hidden /> notificado
                      </motion.span>
                    )}
                  </>
                )}
              </span>
            </div>
            {s.papel && <p className="mt-1 leading-relaxed text-ink-2">{s.papel}</p>}
          </li>
        ))}
        <li aria-live="polite">
          {enviado && (
            <motion.div
              // animação própria (fora do stagger): começa junto com a 4ª confirmação e termina em 0,24 s
              initial={{ opacity: 0, transform: reduzir ? "none" : "translateY(4px)" }}
              animate={{ opacity: 1, transform: "translateY(0px)" }}
              transition={{ duration: 0.09, ease: "easeOut", delay: 0.15 }}
              className="mt-1 flex items-start gap-2 rounded-lg p-2.5 text-xs" style={{ background: "color-mix(in oklab, var(--st-good) 12%, transparent)" }}>
              <CheckCheck size={14} className="mt-0.5 shrink-0" style={{ color: "var(--st-good)" }} aria-hidden />
              <span>
                <span className="font-medium">Alerta simulado às {hora}:</span> {n} setor(es) notificado(s), triagem até {prazo}. Nenhuma chamada ao Bitrix24 foi
                feita (LGPD).
              </span>
            </motion.div>
          )}
        </li>
      </motion.ul>
      <button
        type="button"
        onClick={() => {
          setHora(new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
          setRodada((r) => r + 1);
        }}
        className="mt-3 inline-flex h-8 items-center gap-1.5 rounded-lg bg-accent px-3 text-xs font-medium text-white transition-transform duration-150 active:scale-[0.97]"
      >
        {enviado ? <RotateCcw size={13} aria-hidden /> : <BellRing size={13} aria-hidden />}
        {enviado ? "Disparar novamente (simulação)" : "Disparar Alerta Multi-Setor (Simulação)"}
      </button>
    </div>
  );
}
