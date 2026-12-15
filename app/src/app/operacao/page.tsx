import type { Metadata } from "next";
import { AlertTriangle, CalendarClock, CircleDollarSign, FileWarning, Radar, UsersRound } from "lucide-react";

import { FilaOperacional } from "@/components/operacao/FilaOperacional";
import { ValidadorPlanilhas } from "@/components/operacao/ValidadorPlanilhas";
import { DonoTag } from "@/components/ui";
import { listaOperacional, resumoOperacional } from "@/lib/adapters/cxAdapter";
import { brlK, dataHora, int, PERFIL_COR } from "@/lib/format";
import { getPerfil } from "@/lib/session";
import { PERFIS, SETORES } from "@/lib/types";

export const metadata: Metadata = { title: "Fila do dia — Operação · Central de Experiência" };

/**
 * Tela "Clientes em risco" do `central_cx`, adaptada: leitura do dia à esquerda e fila filtrável
 * à direita. A fila chega enxuta pelo adaptador e é filtrada no navegador (920 linhas, < 1 ms).
 */
export default async function OperacaoPage() {
  const perfil = await getPerfil();
  const linhas = listaOperacional();
  const r = resumoOperacional(linhas);
  const maxPerfil = Math.max(1, ...PERFIS.map((p) => r.porPerfil[p]));
  const maxLider = Math.max(1, ...SETORES.map((s) => r.porLider[s]));
  const indicadores = [
    { label: "Clientes em alerta", valor: int(r.emAlerta), detalhe: "triagem multi-setor", Icone: UsersRound, destaque: true },
    { label: "Receita mensal em risco", valor: brlK(r.mrrEmAlerta), detalhe: "nos clientes em alerta", Icone: CircleDollarSign },
    { label: "Vermelho Crítico", valor: int(r.criticos), detalhe: "prioridade máxima", Icone: AlertTriangle },
    { label: "Radar proativo", valor: int(r.proativos), detalhe: "abordar antes da reclamação", Icone: Radar },
    { label: "Cancelamento em andamento", valor: int(r.cancelamentos), detalhe: "pedido aberto", Icone: FileWarning },
  ];

  return (
    <div className="mx-auto max-w-[1600px] space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-ink-2">Operação · retenção</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">Fila do dia</h1>
          <p className="mt-1 text-sm text-ink-2">Clientes em risco e mobilização dos quatro setores.</p>
        </div>
        <div className="flex items-center gap-2 rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm shadow-sm">
          <CalendarClock size={16} className="text-accent" aria-hidden />
          <span>
            <span className="block text-[11px] text-ink-2">Triagem dos quatro setores até</span>
            <span className="font-semibold">{dataHora(r.prazoTriagem)}</span>
          </span>
        </div>
      </header>

      {perfil === "operacional" && <ValidadorPlanilhas />}

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5" aria-label="Indicadores da operação">
        {indicadores.map(({ label, valor, detalhe, Icone, destaque }) => (
          <article key={label} className={`operacao-stat-card ${destaque ? "operacao-stat-primary" : ""}`}>
            <div className="flex items-center justify-between gap-3">
              <span className="text-xs font-medium text-ink-2">{label}</span>
              <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-surface-2 text-ink-2">
                <Icone size={16} aria-hidden />
              </span>
            </div>
            <div className="tabular mt-2 text-2xl font-semibold tracking-tight">{valor}</div>
            <p className="mt-1 text-xs text-ink-2">{detalhe}</p>
          </article>
        ))}
      </section>

      <section className="grid gap-4 xl:grid-cols-2" aria-label="Distribuição dos alertas">
        <article className="card p-5 sm:p-6">
          <header className="mb-5">
            <h2 className="text-base font-semibold">Motivo principal dos clientes em alerta</h2>
            <p className="mt-1 text-xs text-ink-2">Distribuição por perfil dominante</p>
          </header>
          <ul className="space-y-4">
            {PERFIS.map((p) => (
              <li key={p} className="grid grid-cols-[9rem_minmax(0,1fr)_2.5rem] items-center gap-3 text-sm">
                <span className="truncate">{p}</span>
                <span className="h-2.5 overflow-hidden rounded-full bg-surface-2">
                  <span className="block h-full origin-left rounded-full" style={{ background: PERFIL_COR[p], transform: `scaleX(${r.porPerfil[p] / maxPerfil})` }} />
                </span>
                <b className="tabular text-right">{r.porPerfil[p]}</b>
              </li>
            ))}
          </ul>
        </article>

        <article className="card p-5 sm:p-6">
          <header className="mb-5">
            <h2 className="text-base font-semibold">Setor líder da triagem</h2>
            <p className="mt-1 text-xs text-ink-2">Responsável por conduzir o próximo passo</p>
          </header>
          <ul className="space-y-4">
            {SETORES.map((s) => (
              <li key={s} className="grid grid-cols-[9rem_minmax(0,1fr)_2.5rem] items-center gap-3 text-sm">
                <span><DonoTag dono={s} /></span>
                <span className="h-2.5 overflow-hidden rounded-full bg-surface-2">
                  <span className="block h-full origin-left rounded-full bg-ink-2" style={{ transform: `scaleX(${r.porLider[s] / maxLider})` }} />
                </span>
                <b className="tabular text-right">{r.porLider[s]}</b>
              </li>
            ))}
          </ul>
        </article>
      </section>

      <p className="flex items-start gap-2 rounded-xl border border-border bg-surface px-4 py-3 text-xs leading-relaxed text-ink-2">
        <AlertTriangle className="mt-0.5 shrink-0 text-accent" size={14} aria-hidden />
        Todo alerta notifica NOC, Comercial, Projetos e Financeiro ao mesmo tempo; o setor líder conduz a triagem. Inclui {r.preventivos} alerta(s) preventivo(s) de clientes Verdes no radar.
      </p>

      {/* Só os clientes em alerta vão na página; os Verdes chegam sob demanda (/api/operacao/linhas). */}
      <FilaOperacional linhas={linhas.filter((l) => l.faixa !== "VERDE")} porFaixa={r.porFaixa} />
    </div>
  );
}
