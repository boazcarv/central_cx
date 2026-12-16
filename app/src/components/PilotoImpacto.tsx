"use client";

import { type ReactNode, useMemo, useState } from "react";

import { brlK, FAIXA_ROTULO, int, pct } from "@/lib/format";
import type { Faixa } from "@/lib/types";

import { AnimatedNumber as N } from "./motion/AnimatedNumber";
import { FaixaBadge } from "./ui";

export interface BaseFaixa {
  faixa: Faixa;
  clientes: number;
  cancelEsperados: number;
  mrr: number;
  mrrEsperado: number;
}

const PRESETS = [20, 30, 40];

/**
 * Simulador de Impacto do Piloto. Duas leituras lado a lado:
 *  - "Clientes em risco retidos": taxa × clientes/MRR das faixas selecionadas (leitura comercial direta);
 *  - "Ajustado pelo modelo": taxa × cancelamentos esperados (Σ probabilidade 90d), o ganho provável.
 */
export function PilotoImpacto({ base }: { base: BaseFaixa[] }) {
  const [taxa, setTaxa] = useState(30);
  const [faixas, setFaixas] = useState<Record<string, boolean>>(Object.fromEntries(base.map((b) => [b.faixa, true])));

  const r = useMemo(() => {
    const sel = base.filter((b) => faixas[b.faixa]);
    const soma = (k: keyof Omit<BaseFaixa, "faixa">) => sel.reduce((s, b) => s + b[k], 0);
    const t = taxa / 100;
    return {
      clientes: soma("clientes"),
      mrr: soma("mrr"),
      esperados: soma("cancelEsperados"),
      mrrEsperado: soma("mrrEsperado"),
      retidos: t * soma("clientes"),
      mrrRetido: t * soma("mrr"),
      evitados: t * soma("cancelEsperados"),
      mrrPreservado: t * soma("mrrEsperado"),
    };
  }, [base, faixas, taxa]);

  return (
    <div className="grid gap-5">
      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label htmlFor="taxa" className="flex items-baseline justify-between text-xs text-ink-2">
            Taxa de retenção do piloto
            <span className="tabular text-2xl font-semibold text-ink">{taxa}%</span>
          </label>
          <input
            id="taxa"
            type="range"
            min={5}
            max={80}
            step={5}
            value={taxa}
            onChange={(e) => setTaxa(Number(e.target.value))}
            className="mt-2 w-full accent-[var(--accent)]"
          />
          <div className="mt-2 flex gap-1.5">
            {PRESETS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setTaxa(p)}
                aria-pressed={taxa === p}
                className={`rounded-md border px-2 py-0.5 text-xs ${taxa === p ? "border-accent bg-accent/10 font-medium" : "border-border text-ink-2 hover:text-ink"}`}
              >
                {p}%
              </button>
            ))}
          </div>
        </div>
        <fieldset>
          <legend className="mb-1.5 text-xs text-ink-2">Clientes em risco incluídos</legend>
          <div className="space-y-1.5">
            {base.map((b) => (
              <label key={b.faixa} className="flex cursor-pointer items-center justify-between gap-2 text-xs">
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={!!faixas[b.faixa]}
                    onChange={(e) => setFaixas((s) => ({ ...s, [b.faixa]: e.target.checked }))}
                    className="accent-[var(--accent)]"
                  />
                  <FaixaBadge faixa={b.faixa} />
                </span>
                <span className="tabular text-ink-2">
                  {int(b.clientes)} · {brlK(b.mrr)}
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>

      <div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Kpi
            label="Cancelamentos evitados"
            valor={<N value={r.retidos} format="int" />}
            detalhe={
              <>
                de <N value={r.clientes} /> clientes em risco
              </>
            }
            ajustado={
              <>
                <N value={r.evitados} format="num1" /> pelo modelo
              </>
            }
          />
          <Kpi
            label="MRR preservado"
            valor={<N value={r.mrrRetido} format="brlK" />}
            detalhe="por mês"
            ajustado={
              <>
                <N value={r.mrrPreservado} format="brlK" /> pelo modelo
              </>
            }
          />
          <Kpi
            label="ARR preservado"
            valor={<N value={12 * r.mrrRetido} format="brlK" />}
            detalhe="MRR × 12"
            ajustado={
              <>
                <N value={12 * r.mrrPreservado} format="brlK" /> pelo modelo
              </>
            }
          />
        </div>
        <table className="tabular mt-4 w-full text-xs">
          <caption className="sr-only">Detalhe do cálculo do impacto do piloto</caption>
          <thead className="text-ink-2">
            <tr>
              <th className="py-1 text-left font-normal">Leitura</th>
              <th className="py-1 pl-3 text-right font-normal">Base</th>
              <th className="py-1 pl-3 text-right font-normal">Retidos ({taxa}%)</th>
              <th className="py-1 pl-3 text-right font-normal">MRR preservado</th>
              <th className="py-1 pl-3 text-right font-normal">ARR preservado</th>
            </tr>
          </thead>
          <tbody>
            <tr className="border-t border-line">
              <td className="py-1.5">Clientes em risco retidos</td>
              <td className="py-1.5 pl-3 text-right">
                <N value={r.clientes} /> clientes · <N value={r.mrr} format="brl" />
              </td>
              <td className="py-1.5 pl-3 text-right"><N value={r.retidos} format="num1" /></td>
              <td className="py-1.5 pl-3 text-right"><N value={r.mrrRetido} format="brl" /></td>
              <td className="py-1.5 pl-3 text-right"><N value={12 * r.mrrRetido} format="brl" /></td>
            </tr>
            <tr className="border-t border-line">
              <td className="py-1.5">Ajustado pelo modelo (90d)</td>
              <td className="py-1.5 pl-3 text-right">
                <N value={r.esperados} format="num1" /> pedidos esperados · <N value={r.mrrEsperado} format="brl" />
              </td>
              <td className="py-1.5 pl-3 text-right"><N value={r.evitados} format="num1" /></td>
              <td className="py-1.5 pl-3 text-right"><N value={r.mrrPreservado} format="brl" /></td>
              <td className="py-1.5 pl-3 text-right"><N value={12 * r.mrrPreservado} format="brl" /></td>
            </tr>
          </tbody>
        </table>
        <p className="mt-3 text-xs leading-relaxed text-ink-2">
          A primeira leitura supõe que todos os clientes em risco cancelariam sem ação. A leitura ajustada usa a probabilidade do modelo
          (pedidos de cancelamento total ou parcial esperados em 90 dias = {pct(r.clientes ? r.esperados / r.clientes : 0)} dos clientes
          selecionados) e é o ganho provável do piloto. Faixas incluídas:{" "}
          {base
            .filter((b) => faixas[b.faixa])
            .map((b) => FAIXA_ROTULO[b.faixa])
            .join(", ") || "nenhuma"}
          .
        </p>
      </div>
    </div>
  );
}

function Kpi({ label, valor, detalhe, ajustado }: { label: string; valor: ReactNode; detalhe: ReactNode; ajustado: ReactNode }) {
  return (
    <div className="rounded-lg bg-surface-2 p-3">
      <div className="text-xs text-ink-2">{label}</div>
      <div className="tabular mt-0.5 text-xl font-semibold tracking-tight whitespace-nowrap">{valor}</div>
      <div className="text-xs text-ink-2">{detalhe}</div>
      <div className="tabular mt-1.5 border-t border-line pt-1.5 text-xs">{ajustado}</div>
    </div>
  );
}
