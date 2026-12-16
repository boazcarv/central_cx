"use client";

import { LayoutGroup, motion } from "framer-motion";
import { ArrowRight, FlaskConical } from "lucide-react";
import { useMemo, useState } from "react";

import { brlK, FAIXA_COR, FAIXA_ROTULO, int, pct, scoreTxt } from "@/lib/format";
import { FAIXAS, type Cenario, type Faixa } from "@/lib/types";

import { AnimatedNumber as N } from "./motion/AnimatedNumber";
import { TRANSICAO } from "./motion/tokens";
import { FaixaBadge } from "./ui";

type Chave = "i" | "b" | "c";
const ORDEM: Chave[] = ["i", "b", "c"];

export interface CarteiraItem {
  v: number; // valor mensal
  f: Record<string, number>; // chave do cenário -> índice da faixa em FAIXAS
}

function chave(sel: Record<Chave, boolean>) {
  return ORDEM.filter((k) => sel[k]).join("") || "base";
}

/**
 * Simulador "E se?": os cenários foram RECALCULADOS pelos modelos treinados no pipeline
 * (2³ combinações por cliente); aqui apenas selecionamos a combinação.
 */
export function WhatIf({
  nome,
  cenarios,
  rotulos,
  aplicavel,
  detalhes,
  carteira,
}: {
  nome: string;
  cenarios: Record<string, Cenario>;
  rotulos: Record<Chave, string>;
  aplicavel: Record<Chave, boolean>;
  detalhes: Record<Chave, string>;
  carteira: CarteiraItem[];
}) {
  const [sel, setSel] = useState<Record<Chave, boolean>>({ i: false, b: false, c: false });
  const [escopo, setEscopo] = useState<"cliente" | "carteira">("cliente");
  const k = chave(sel);
  const base = cenarios.base;
  const sim = cenarios[k];
  const delta = sim.score - base.score;

  const port = useMemo(() => {
    const agg = (kk: string) => {
      const n = FAIXAS.map(() => 0);
      let mrr = 0;
      for (const it of carteira) {
        const fi = it.f[kk];
        n[fi] += 1;
        if (fi <= 1) mrr += it.v;
      }
      return { n, mrr };
    };
    return { base: agg("base"), sim: agg(k) };
  }, [carteira, k]);

  return (
    <div>
      <LayoutGroup id="whatif-escopo">
        <div className="mb-4 inline-flex rounded-lg bg-surface-2 p-0.5 text-xs">
          {(["cliente", "carteira"] as const).map((e) => (
            <button
              key={e}
              type="button"
              onClick={() => setEscopo(e)}
              className={`relative rounded-md px-3 py-1 ${escopo === e ? "font-medium text-ink" : "text-ink-2"}`}
            >
              {escopo === e && <motion.span layoutId="escopo-ativo" transition={TRANSICAO} className="absolute inset-0 rounded-md bg-surface shadow-sm" aria-hidden />}
              <span className="relative">{e === "cliente" ? `Este cliente` : "Carteira inteira"}</span>
            </button>
          ))}
        </div>
      </LayoutGroup>

      <fieldset className="space-y-2">
        <legend className="mb-2 text-xs text-ink-2">E se…</legend>
        {ORDEM.map((c) => {
          const desab = escopo === "cliente" && !aplicavel[c];
          return (
            <label
              key={c}
              className={`flex items-start gap-3 rounded-lg border border-border p-3 ${desab ? "opacity-50" : "cursor-pointer hover:bg-surface-2"}`}
            >
              <input
                type="checkbox"
                disabled={desab}
                checked={sel[c] && !desab}
                onChange={(e) => setSel((s) => ({ ...s, [c]: e.target.checked }))}
                className="mt-0.5 accent-[var(--accent)]"
              />
              <span>
                <span className="block text-sm font-medium">{rotulos[c]}</span>
                <span className="text-xs text-ink-2">{escopo === "cliente" ? detalhes[c] : "aplicado a todos os clientes que têm esse sinal no corte"}</span>
              </span>
            </label>
          );
        })}
      </fieldset>

      {escopo === "cliente" ? (
        <div className="mt-5 rounded-xl bg-surface-2 p-4">
          <div className="mb-3 flex items-center gap-1.5 text-xs text-ink-2">
            <FlaskConical size={13} /> {nome}
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <div>
              <div className="text-xs text-ink-2">Hoje</div>
              <div className="tabular text-3xl font-semibold">{scoreTxt(base.score)}</div>
              <FaixaBadge faixa={base.faixa} />
              <div className="mt-1 text-xs text-ink-2">{pct(base.prob)} em 90d</div>
            </div>
            <ArrowRight className="text-ink-2" />
            <div>
              <div className="text-xs text-ink-2">Cenário</div>
              <N className="block text-3xl font-semibold" value={sim.score} format="score" />
              <FaixaBadge faixa={sim.faixa} />
              <div className="mt-1 text-xs text-ink-2">
                <N value={sim.prob} format="pct" /> em 90d
              </div>
            </div>
            <div className="ml-auto text-right">
              <div className="text-xs text-ink-2">Variação</div>
              <div className="tabular text-xl font-semibold">
                {delta === 0 ? "0" : `${delta > 0 ? "+" : "−"}${Math.abs(delta).toFixed(1)}`} pts
              </div>
              {sim.faixa !== base.faixa && <div className="text-xs font-medium">muda de faixa</div>}
            </div>
          </div>
          {k !== "base" && delta === 0 && (
            <p className="mt-3 text-xs text-ink-2">
              O modelo não muda: o histórico de 30/60/90 dias (que continua existindo) é o que sustenta o risco deste cliente.
            </p>
          )}
        </div>
      ) : (
        <div className="mt-5 rounded-xl bg-surface-2 p-4">
          <table className="tabular w-full text-sm">
            <thead className="text-xs text-ink-2">
              <tr>
                <th className="pb-1 text-left font-normal">Faixa</th>
                <th className="pb-1 text-right font-normal">Hoje</th>
                <th className="pb-1 text-right font-normal">Cenário</th>
                <th className="pb-1 text-right font-normal">Δ</th>
              </tr>
            </thead>
            <tbody>
              {FAIXAS.map((f: Faixa, i) => {
                const d = port.sim.n[i] - port.base.n[i];
                return (
                  <tr key={f} className="border-t border-line">
                    <td className="py-1.5">
                      <span className="inline-flex items-center gap-1.5">
                        <span className="size-2.5 rounded-sm" style={{ background: FAIXA_COR[f] }} />
                        {FAIXA_ROTULO[f]}
                      </span>
                    </td>
                    <td className="py-1.5 text-right">{int(port.base.n[i])}</td>
                    <td className="py-1.5 text-right font-medium">
                      <N value={port.sim.n[i]} />
                    </td>
                    <td className="py-1.5 text-right text-ink-2">{d === 0 ? "—" : (d > 0 ? "+" : "") + d}</td>
                  </tr>
                );
              })}
              <tr className="border-t border-line">
                <td className="py-1.5">MRR em risco (Vermelho/Crítico)</td>
                <td className="py-1.5 text-right">{brlK(port.base.mrr)}</td>
                <td className="py-1.5 text-right font-medium">
                  <N value={port.sim.mrr} format="brlK" />
                </td>
                <td className="py-1.5 text-right text-ink-2">{brlK(port.sim.mrr - port.base.mrr)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
