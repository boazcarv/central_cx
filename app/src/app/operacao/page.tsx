import type { Metadata } from "next";

import { FilaOperacional } from "@/components/operacao/FilaOperacional";
import { DonoTag } from "@/components/ui";
import { listaOperacional, resumoOperacional } from "@/lib/adapters/cxAdapter";
import { brlK, dataHora, int, PERFIL_COR } from "@/lib/format";
import { PERFIS, SETORES } from "@/lib/types";

export const metadata: Metadata = { title: "Fila do dia — Operação · Central de Experiência" };

/**
 * Tela "Clientes em risco" do `central_cx`, adaptada: leitura do dia à esquerda e fila filtrável
 * à direita. A fila chega enxuta pelo adaptador e é filtrada no navegador (920 linhas, < 1 ms).
 */
export default function OperacaoPage() {
  const linhas = listaOperacional();
  const r = resumoOperacional(linhas);
  const maxPerfil = Math.max(1, ...PERFIS.map((p) => r.porPerfil[p]));
  const maxLider = Math.max(1, ...SETORES.map((s) => r.porLider[s]));
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,4fr)_minmax(0,7fr)]">
      <section className="h-fit rounded-xl bg-surface-2 p-6 lg:sticky lg:top-4" aria-label="Leitura do dia">
        <div className="tabular text-7xl font-semibold leading-none tracking-tight" style={{ color: "var(--st-critical)" }}>
          {r.emAlerta}
        </div>
        <h1 className="mt-3 text-xl font-semibold leading-snug">
          clientes em alerta, com triagem dos 4 setores até {dataHora(r.prazoTriagem)}
        </h1>
        <dl className="mt-5 grid grid-cols-2 gap-x-5 gap-y-4">
          {[
            [brlK(r.mrrEmAlerta), "de receita mensal nesses clientes"],
            [int(r.criticos), "em Vermelho Crítico"],
            [int(r.proativos), "no radar proativo (abordar antes da reclamação)"],
            [int(r.cancelamentos), "com pedido de cancelamento em andamento"],
          ].map(([v, l]) => (
            <div key={l}>
              <dt className="sr-only">{l}</dt>
              <dd className="tabular text-2xl font-semibold leading-tight">{v}</dd>
              <dd className="text-xs text-ink-2">{l}</dd>
            </div>
          ))}
        </dl>

        <h2 className="mt-6 mb-2 text-sm font-semibold">Motivo principal dos clientes em alerta</h2>
        <ul className="space-y-1.5">
          {PERFIS.map((p) => (
            <li key={p} className="grid grid-cols-[8.5em_minmax(0,1fr)_2.5em] items-center gap-2.5 text-sm">
              <span>{p}</span>
              <span className="h-2.5 overflow-hidden rounded-sm bg-surface">
                <span className="block h-full origin-left rounded-sm" style={{ background: PERFIL_COR[p], transform: `scaleX(${r.porPerfil[p] / maxPerfil})` }} />
              </span>
              <b className="tabular text-right">{r.porPerfil[p]}</b>
            </li>
          ))}
        </ul>

        <h2 className="mt-6 mb-2 text-sm font-semibold">Setor líder da triagem</h2>
        <ul className="space-y-1.5">
          {SETORES.map((s) => (
            <li key={s} className="grid grid-cols-[8.5em_minmax(0,1fr)_2.5em] items-center gap-2.5 text-sm">
              <span><DonoTag dono={s} /></span>
              <span className="h-2.5 overflow-hidden rounded-sm bg-surface">
                <span className="block h-full origin-left rounded-sm bg-ink-2" style={{ transform: `scaleX(${r.porLider[s] / maxLider})` }} />
              </span>
              <b className="tabular text-right">{r.porLider[s]}</b>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-xs text-ink-2">
          Todo alerta notifica NOC, Comercial, Projetos e Financeiro ao mesmo tempo; o setor líder conduz a triagem. Inclui {r.preventivos} alerta(s) preventivo(s) de clientes Verdes no radar.
        </p>
      </section>

      {/* Só os clientes em alerta vão na página; os Verdes chegam sob demanda (/api/operacao/linhas). */}
      <FilaOperacional linhas={linhas.filter((l) => l.faixa !== "VERDE")} porFaixa={r.porFaixa} />
    </div>
  );
}
