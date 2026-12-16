import { ArrowLeft, Ban, BellRing, Database, Gauge, MessagesSquare, Network, Radar, RadioTower, Receipt, TicketCheck } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionChecklist } from "@/components/ActionChecklist";
import { ComunicacaoProativa } from "@/components/ComunicacaoProativa";
import { DisparoAlerta } from "@/components/motion/DisparoAlerta";
import { Reveal, RevealRow } from "@/components/motion/Reveal";
import { Timeline } from "@/components/charts/Timeline";
import { Card, DonoTag, FaixaBadge, PerfilChip } from "@/components/ui";
import { empresaCurta, getCliente, getSnapshot, getTimeline } from "@/lib/data";
import { brl, data, dataHora, duracao, FAIXA_COR, scoreTxt, GRUPO_COR, GRUPO_ROTULO, int, num, pct, vigenciaTexto } from "@/lib/format";
import { JANELAS, SETORES, type Cliente, type Evidencia, type Grupo, type Ponto } from "@/lib/types";

export async function generateMetadata({ params }: PageProps<"/admin/clientes/[id]">): Promise<Metadata> {
  const c = getCliente(Number((await params).id));
  return { title: c ? `${c.nome} — Raio-X` : "Cliente não encontrado" };
}

const FONTE_ICONE: Record<string, typeof Database> = { Zabbix: RadioTower, Bitrix24: TicketCheck, Omie: Receipt };

export default async function RaioX({ params }: PageProps<"/admin/clientes/[id]">) {
  const id = Number((await params).id);
  const c = getCliente(id);
  if (!c) notFound();
  const { meta } = getSnapshot();
  const tl = getTimeline(id);

  const porFonte = new Map<string, Evidencia[]>();
  for (const e of c.evidencias) porFonte.set(e.fonte, [...(porFonte.get(e.fonte) ?? []), e]);

  return (
    <>
      <Link href="/admin/fila" className="mb-3 inline-flex items-center gap-1 text-xs text-ink-2 hover:text-ink">
        <ArrowLeft size={12} /> Fila de ação
      </Link>
      <header className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{c.nome}</h1>
          <p className="mt-1 text-sm text-ink-2">
            {c.razao_social} · CNPJ {c.cnpj} · #{c.id}
          </p>
          <p className="mt-1 text-xs text-ink-2">
            {c.segmento} · {empresaCurta(c.empresa_contrato)} · {c.area_atuacao} · SLA base {c.sla_base} · {c.municipio}/{c.uf}
          </p>
        </div>
        <dl className="tabular grid grid-cols-3 gap-x-6 gap-y-1 text-sm">
          <dt className="text-xs text-ink-2">Valor mensal</dt>
          <dt className="text-xs text-ink-2">Pontos ativos</dt>
          <dt className="text-xs text-ink-2">Vigência</dt>
          <dd className="font-medium">{brl(c.valor_mensal)}</dd>
          <dd className="font-medium">
            {c.n_pontos_ativos} <span className="text-xs font-normal text-ink-2">({c.pontos_em_risco} em risco)</span>
          </dd>
          <dd className="font-medium">
            {data(c.vigencia_fim)} <span className="block text-xs font-normal text-ink-2">{vigenciaTexto(c.vigencia_status, c.dias_para_vigencia_fim)}</span>
          </dd>
        </dl>
      </header>

      {c.atendimento_proativo && (
        <div className="card mb-4 flex flex-wrap items-center gap-2 border-l-4 px-4 py-3 text-sm" style={{ borderLeftColor: "var(--cat-1)" }}>
          <Radar size={16} style={{ color: "var(--cat-1)" }} aria-hidden />
          <span className="font-medium">Atendimento proativo:</span>
          {c.radar_proativo[0].incidentes} alarmes Zabbix e {c.radar_proativo[0].chamados} chamado(s) em {c.radar_proativo[0].ponto_curto} nos últimos{" "}
          {meta.radar_proativo.janela_dias} dias
          {c.financeiro.titulos_atrasados === 0 && " (sem atraso no Omie)"}. Abordar o cliente antes que ele reclame.
        </div>
      )}

      {c.cancelamento_em_andamento && (
        <div className="card mb-4 flex items-center gap-2 border-l-4 px-4 py-3 text-sm" style={{ borderLeftColor: "var(--st-critical)" }}>
          <Ban size={16} style={{ color: "var(--st-critical)" }} aria-hidden />
          Cliente com pedido de cancelamento parcial em andamento — os pontos já solicitados não entram no score.
        </div>
      )}

      <Reveal className="grid gap-4 xl:grid-cols-3">
        <Card
          className="xl:col-span-2"
          title={
            <span className="flex items-center gap-2">
              <Gauge size={16} aria-hidden /> Diagnóstico em 10 segundos
            </span>
          }
        >
          <div className="grid gap-5 md:grid-cols-[200px_1fr]">
            <div className="flex flex-col items-start gap-3 rounded-xl bg-surface-2 p-4">
              <div>
                <div className="text-xs text-ink-2">Score de risco</div>
                <div className="tabular text-5xl font-semibold tracking-tight">{scoreTxt(c.score)}</div>
              </div>
              <FaixaBadge faixa={c.faixa} size="lg" />
              <ScoreBar score={c.score} />
              <div className="text-xs text-ink-2">
                Prob. de pedido em 90 dias: <span className="font-medium text-ink">{pct(c.probabilidade_90d)}</span>
                <br />({num(c.probabilidade_90d / meta.taxa_base_cliente_90d, 1)}× a taxa base)
              </div>
              <div>
                <div className="mb-1 text-xs text-ink-2">Perfil dominante</div>
                <span className="text-base font-medium">
                  <PerfilChip perfil={c.perfil} />
                </span>
              </div>
              <div className="text-xs text-ink-2">
                Score definido pelo {c.origem_score === "ponto" ? "pior ponto (risco de cancelamento parcial)" : "modelo de cliente (risco total)"}
              </div>
            </div>
            <div className="min-w-0 space-y-4">
              <p className="text-sm leading-relaxed">{c.interpretacao}</p>
              {(c.fontes_relevantes.length > 0 || c.agravantes.length > 0) && (
                <div className="flex flex-wrap gap-2 text-xs">
                  {c.fontes_relevantes.map((f) => (
                    <span key={f} className="rounded-md bg-surface-2 px-2 py-1">
                      <PerfilChip perfil={f} /> relevante
                    </span>
                  ))}
                  {c.agravantes.map((a) => (
                    <span key={a} className="rounded-md bg-surface-2 px-2 py-1">
                      Agravante: {a}
                    </span>
                  ))}
                </div>
              )}
              <div className="space-y-3">
                {[...porFonte.entries()].map(([fonte, evs]) => {
                  const Icon = FONTE_ICONE[fonte] ?? Database;
                  return (
                    <div key={fonte}>
                      <div className="mb-1 flex items-center gap-1.5 text-xs font-medium text-ink-2">
                        <Icon size={13} aria-hidden /> {fonte}
                      </div>
                      <ul className="space-y-1">
                        {evs.map((e, i) => (
                          <li key={i} className="flex gap-2 text-sm">
                            <span className="mt-1.5 size-2 shrink-0 rounded-full" style={{ background: GRUPO_COR[e.grupo] }} aria-hidden />
                            {e.texto}
                          </li>
                        ))}
                      </ul>
                    </div>
                  );
                })}
              </div>
              <Contribuicoes c={c} />
            </div>
          </div>
        </Card>

        <Card title="Checklist de ações" subtitle="Playbook com dono e prazo (a partir do corte)">
          <ActionChecklist clienteId={c.id} acoes={c.acoes} />
        </Card>
      </Reveal>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card
          title={
            <span className="flex items-center gap-2">
              <BellRing size={16} aria-hidden /> Mobilização multi-setor
            </span>
          }
          subtitle={
            c.mobilizacao
              ? `Alerta ${c.mobilizacao.tipo === "risco" ? "de risco" : "preventivo"} no Bitrix24 · triagem em ${c.mobilizacao.sla_triagem_horas}h`
              : "Sem alerta: cliente Verde e fora do radar proativo"
          }
        >
          <Mobilizacao c={c} />
        </Card>
        <Card
          className="xl:col-span-2"
          title={
            <span className="flex items-center gap-2">
              <MessagesSquare size={16} aria-hidden /> Comunicação Proativa (Bitrix24)
            </span>
          }
          subtitle="Mensagens prontas para WhatsApp (API Oficial Meta), SMS (API) e E-mail (Google Workspace), com o ponto afetado e o status do NOC e do Comercial"
        >
          {c.comunicacao ? (
            <ComunicacaoProativa com={c.comunicacao} />
          ) : (
            <p className="text-sm text-ink-2">
              Cliente Verde sem concentração recente de alarmes: nenhuma comunicação proativa é sugerida. Mantém o contato de relacionamento no
              ciclo regular.
            </p>
          )}
        </Card>
      </div>

      <Reveal className="mt-4">
      <Card
        title="Linha do tempo unificada — últimos 90 dias"
        subtitle={`Zabbix × Bitrix24 × Omie de ${data(tl.meta.inicio)} a ${data(tl.meta.fim)} · passe o mouse para detalhes`}
      >
        <Timeline eventos={tl.eventos} inicio={tl.meta.inicio} fim={tl.meta.fim} />
      </Card>
      </Reveal>

      <Reveal className="mt-4">
        <Card title="Saúde por ponto (bitrix_pontos)" subtitle="Ordenado pelo score do ponto; destacados os que puxam o score do cliente">
          <TabelaPontos c={c} />
        </Card>
      </Reveal>

      <Card className="mt-4" title="Métricas do cliente por janela" subtitle="Soma dos pontos ativos (30 / 60 / 90 dias antes do corte)">
        <MetricasJanelas c={c} />
      </Card>
    </>
  );
}

function Mobilizacao({ c }: { c: Cliente }) {
  const m = c.mobilizacao;
  if (!m) {
    return <p className="text-sm text-ink-2">Os setores não são acionados; o monitoramento automático segue ativo.</p>;
  }
  return (
    <div className="space-y-4">
      <div className="rounded-lg bg-surface-2 p-3">
        <div className="text-xs text-ink-2">Setor líder</div>
        <div className="mt-1">
          <DonoTag dono={m.setor_lider} />
        </div>
        <p className="mt-1.5 text-xs text-ink-2 first-letter:uppercase">{m.motivo_lider}</p>
        <div className="tabular mt-2 text-xs">
          Triagem até <span className="font-medium">{dataHora(m.prazo_triagem)}</span>
          <span className="text-ink-2"> (alerta em {dataHora(m.alerta_em)})</span>
        </div>
      </div>
      <DisparoAlerta
        prazo={dataHora(m.prazo_triagem)}
        setores={SETORES.map((s) => ({ setor: s, papel: m.papeis[s], notificado: m.setores_notificados.includes(s), lider: s === m.setor_lider }))}
      />
      {c.radar_proativo.length > 0 && (
        <div>
          <div className="mb-1 flex items-center gap-1.5 text-xs font-medium">
            <Radar size={13} aria-hidden /> Pontos no radar proativo
          </div>
          <ul className="space-y-1 text-xs">
            {c.radar_proativo.map((p) => (
              <li key={p.ponto_id} className="flex justify-between gap-2">
                <span className="truncate">{p.ponto_curto}</span>
                <span className="tabular whitespace-nowrap text-ink-2">
                  {p.incidentes} alarmes · {p.chamados} ch.{p.incidentes_abertos > 0 && " · ativo"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ScoreBar({ score }: { score: number }) {
  const segs = [
    { de: 0, ate: 35, cor: FAIXA_COR.VERDE },
    { de: 35, ate: 55, cor: FAIXA_COR.AMARELO },
    { de: 55, ate: 75, cor: FAIXA_COR.VERMELHO },
    { de: 75, ate: 100, cor: FAIXA_COR["VERMELHO CRÍTICO"] },
  ];
  return (
    <div className="w-full" aria-hidden>
      <div className="relative flex h-2 w-full gap-[2px]">
        {segs.map((s) => (
          <div key={s.de} className="h-full rounded-sm opacity-40" style={{ width: `${s.ate - s.de}%`, background: s.cor }} />
        ))}
        <div className="absolute -top-1 h-4 w-1 rounded-full bg-ink ring-2 ring-surface-2" style={{ left: `calc(${Math.min(score, 99.5)}% - 2px)` }} />
      </div>
      <div className="tabular mt-1 flex justify-between text-[10px] text-ink-2">
        <span>0</span>
        <span>35</span>
        <span>55</span>
        <span>75</span>
        <span>100</span>
      </div>
    </div>
  );
}

/** Contribuição de cada fonte em log-odds (positivo = aumenta o risco). Barras divergentes a partir do zero. */
function Contribuicoes({ c }: { c: Cliente }) {
  const grupos: Grupo[] = ["tecnico", "financeiro", "relacionamento", "contexto"];
  const max = Math.max(1, ...grupos.map((g) => Math.abs(c.contribuicoes[g])));
  return (
    <div>
      <div className="mb-2 text-xs text-ink-2">Quanto cada fonte move o risco (log-odds vs. cliente mediano; ≥ 0,41 = relevante)</div>
      <div className="space-y-1.5">
        {grupos.map((g) => {
          const v = c.contribuicoes[g];
          const w = (Math.abs(v) / max) * 50;
          return (
            <div key={g} className="grid grid-cols-[130px_1fr_52px] items-center gap-2 text-xs">
              <span>{GRUPO_ROTULO[g]}</span>
              <div className="relative h-3">
                <div className="absolute top-0 left-1/2 h-full w-px bg-axis" style={{ background: "var(--axis)" }} />
                <div
                  className="absolute top-0.5 h-2"
                  style={{
                    background: GRUPO_COR[g],
                    width: `${w}%`,
                    left: v >= 0 ? "50%" : `${50 - w}%`,
                    borderRadius: v >= 0 ? "0 4px 4px 0" : "4px 0 0 4px",
                  }}
                />
              </div>
              <span className="tabular text-right">{(v >= 0 ? "+" : "") + num(v, 2)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function MetricasJanelas({ c }: { c: Cliente }) {
  const linhas: [string, (j: (typeof JANELAS)[number]) => string][] = [
    ["Incidentes Zabbix", (j) => int(c.metricas[j].incidentes)],
    ["… indisponibilidade (sev. 5)", (j) => int(c.metricas[j].incidentes_sev5)],
    ["Tempo indisponível", (j) => duracao(c.metricas[j].indisponibilidade_min)],
    ["Estouros de SLA técnico", (j) => int(c.metricas[j].estouros_sla_tecnico)],
    ["Chamados", (j) => int(c.metricas[j].chamados)],
    ["… repetidos", (j) => int(c.metricas[j].chamados_repetidos)],
    ["… SLA violado", (j) => int(c.metricas[j].chamados_sla_violado)],
    ["Visitas sem resolução", (j) => int(c.metricas[j].visitas_sem_resolucao)],
    ["Atraso médio de pagamento", (j) => `${num(c.metricas[j].atraso_medio_pagamento_dias ?? 0, 0)} d`],
    ["% títulos pagos com atraso", (j) => pct(c.metricas[j].pct_titulos_pagos_com_atraso ?? 0, 0)],
  ];
  return (
    <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
      <table className="tabular w-full text-xs">
        <thead>
          <tr className="text-ink-2">
            <th className="py-1 text-left font-normal">Métrica</th>
            {JANELAS.map((j) => (
              <th key={j} className="py-1 text-right font-normal">
                {j}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {linhas.map(([l, f]) => (
            <tr key={l} className="border-t border-line">
              <td className="py-1.5">{l}</td>
              {JANELAS.map((j) => (
                <td key={j} className="py-1.5 text-right">
                  {f(j)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="self-start rounded-lg bg-surface-2 p-3 text-xs">
        <div className="mb-1 font-medium">Omie no corte</div>
        {int(c.financeiro.titulos_atrasados)} título(s) em atraso · {brl(c.financeiro.valor_atrasado)} · maior atraso {c.financeiro.maior_atraso_dias}d
        <br />
        Histórico do cliente: {num(c.financeiro.atraso_medio_historico_dias, 0)}d · mediana {c.segmento}: {num(c.financeiro.mediana_atraso_segmento_dias, 0)}d
        {c.incidentes_abertos.length > 0 && (
          <>
            <div className="mt-2 mb-1 font-medium">Zabbix no corte</div>
            {c.incidentes_abertos.map((i) => (
              <div key={i.eventid}>
                {i.name} (sev. {i.severity}) desde {dataHora(i.inicio)} — {duracao(i.duracao_min)}
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}

function TabelaPontos({ c }: { c: Cliente }) {
  const puxa = (p: Ponto, i: number) =>
    (c.origem_score === "ponto" && i === 0) || p.faixa === "VERMELHO CRÍTICO" || p.faixa === "VERMELHO" || p.incidentes_abertos > 0;
  return (
    <div className="overflow-x-auto">
      <table className="tabular w-full min-w-[760px] text-xs">
        <thead className="text-left text-ink-2">
          <tr>
            <th className="py-1.5 pr-2 font-normal">Ponto</th>
            <th className="px-2 py-1.5 font-normal">Score</th>
            <th className="px-2 py-1.5 text-right font-normal" title="Incidentes 30 / 60 / 90 dias">
              Incid. 30/60/90
            </th>
            <th className="px-2 py-1.5 text-right font-normal">Indisp. 90d</th>
            <th className="px-2 py-1.5 text-right font-normal">Estouro SLA</th>
            <th className="px-2 py-1.5 text-right font-normal" title="Chamados / repetidos / SLA violado (90 dias)">
              Cham. / rep. / SLA
            </th>
            <th className="px-2 py-1.5 text-right font-normal">Consumo SLA setor</th>
            <th className="px-2 py-1.5 font-normal">Sinais</th>
          </tr>
        </thead>
        <tbody>
          {c.pontos.map((p, i) => {
            const m = p.metricas;
            const destaque = puxa(p, i);
            const consumo = Object.values(p.consumo_sla_setor_min).reduce((s, v) => s + v, 0);
            return (
              <RevealRow
                key={p.id}
                index={i}
                className={`border-t border-line align-top ${destaque ? "bg-surface-2" : ""}`}
                style={destaque ? { boxShadow: `inset 3px 0 0 ${FAIXA_COR[p.faixa]}` } : undefined}
              >
                <td className="py-2 pr-2 pl-2">
                  <div className="font-medium">{p.nome.split(" - ").slice(1).join(" - ") || p.nome}</div>
                  <div className="text-ink-2">
                    {p.etiqueta} · SLA {p.sla_min / 60}h · {p.municipio}
                  </div>
                  {c.origem_score === "ponto" && i === 0 && <div className="mt-0.5 font-medium">↑ define o score do cliente</div>}
                </td>
                <td className="px-2 py-2">
                  <FaixaBadge faixa={p.faixa} score={p.score} />
                  <div className="mt-0.5 text-ink-2">{pct(p.probabilidade_90d)} em 90d</div>
                </td>
                <td className="px-2 py-2 text-right whitespace-nowrap">
                  {m["30d"].incidentes} / {m["60d"].incidentes} / <span className="font-medium">{m["90d"].incidentes}</span>
                </td>
                <td className="px-2 py-2 text-right">{duracao(m["90d"].indisponibilidade_min)}</td>
                <td className="px-2 py-2 text-right">{m["90d"].estouros_sla_tecnico}</td>
                <td className="px-2 py-2 text-right whitespace-nowrap">
                  {m["90d"].chamados} / {m["90d"].chamados_repetidos} / {m["90d"].chamados_sla_violado}
                </td>
                <td className="px-2 py-2 text-right" title={Object.entries(p.consumo_sla_setor_min).map(([k, v]) => `${k}: ${v} min`).join("\n")}>
                  {int(consumo)} min
                  <div className="text-ink-2">{num(consumo / p.sla_min, 1)}× SLA</div>
                </td>
                <td className="px-2 py-2">
                  <div className="flex flex-col gap-0.5">
                    {p.incidentes_abertos > 0 && <span style={{ color: "var(--st-critical)" }} className="font-medium">● incidente ativo</span>}
                    {p.chamados_abertos > 0 && <span>{p.chamados_abertos} chamado(s) aberto(s)</span>}
                    {p.fontes_relevantes.map((f) => (
                      <PerfilChip key={f} perfil={f} />
                    ))}
                    {p.sem_eventos_zabbix && <span className="text-ink-2">sem eventos Zabbix</span>}
                  </div>
                </td>
              </RevealRow>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
