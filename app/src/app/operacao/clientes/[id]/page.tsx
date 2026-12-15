import { ArrowLeft, ChevronLeft, ChevronRight, MapPin, Radar, Siren } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionChecklist } from "@/components/ActionChecklist";
import { ClienteLink } from "@/components/ClienteLink";
import { ComunicacaoProativa } from "@/components/ComunicacaoProativa";
import { DisparoAlerta } from "@/components/motion/DisparoAlerta";
import { Reveal, RevealRow } from "@/components/motion/Reveal";
import { RegistroAcao } from "@/components/operacao/RegistroAcao";
import { Card, DonoTag, FaixaBadge, PerfilChip } from "@/components/ui";
import { fichaOperacional, type CxFicha } from "@/lib/adapters/cxAdapter";
import { brl, data, dataHora, duracao, FAIXA_COR, FONTE_COR, GRUPO_COR, int, vigenciaTexto } from "@/lib/format";
import { SETORES } from "@/lib/types";

export async function generateMetadata({ params }: PageProps<"/operacao/clientes/[id]">): Promise<Metadata> {
  const f = fichaOperacional(Number((await params).id));
  return { title: f ? `${f.nome} — Operação` : "Cliente não encontrado" };
}

const COR_CATEGORIA: Record<string, string> = {
  Técnico: GRUPO_COR.tecnico,
  Financeiro: GRUPO_COR.financeiro,
  Relacionamento: GRUPO_COR.relacionamento,
  Contexto: GRUPO_COR.contexto,
};

function Fonte({ fonte }: { fonte: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium">
      <span className="size-2 rounded-full" style={{ background: FONTE_COR[fonte] ?? "var(--ink-2)" }} aria-hidden />
      {fonte}
    </span>
  );
}

/** Régua 0–100 com os limiares das faixas (do `central_cx`). */
function Regua({ f }: { f: CxFicha }) {
  const cor = FAIXA_COR[f.faixa];
  const limites = f.limites.filter((l) => l.min > 0).sort((a, b) => a.min - b.min);
  return (
    <div className="mt-5">
      <div className="relative h-3 rounded bg-surface">
        <span className="absolute inset-y-0 left-0 rounded" style={{ width: `${f.score}%`, background: cor }} />
        {limites.map((l) => (
          <span key={l.faixa} className="absolute -inset-y-1 w-0.5 bg-ink opacity-50" style={{ left: `${l.min}%` }} title={`${l.faixa} a partir de ${l.min}`} />
        ))}
      </div>
      <div className="mt-1.5 flex justify-between text-xs text-ink-2">
        <span>0</span>
        <span>{limites.map((l) => `${l.min}`).join(" · ")} (limiares das faixas)</span>
        <span>100</span>
      </div>
    </div>
  );
}

function SinaisSemana({ f }: { f: CxFicha }) {
  const max = Math.max(1, ...f.semanas.series.flatMap((s) => s.valores));
  const r = f.semanas.rotulos;
  return (
    <div>
      {f.semanas.series.map((s) => (
        <div key={s.nome} className="mb-2 grid grid-cols-[8.5em_minmax(0,1fr)] items-end gap-2.5 text-xs">
          <span>
            {s.nome}
            <br />
            <b className="tabular text-sm">{s.valores.reduce((a, b) => a + b, 0)}</b> <span className="text-ink-2">em 90 dias</span>
          </span>
          <div className="flex h-11 items-end gap-0.5 border-b border-line">
            {s.valores.map((v, i) => (
              <span
                key={i}
                className="flex-1 rounded-t-[2px]"
                style={{ height: `${(v / max) * 100}%`, background: v ? FONTE_COR[s.fonte] : "transparent" }}
                title={`semana de ${r[i]}: ${v}`}
              />
            ))}
          </div>
        </div>
      ))}
      <div className="ml-[calc(8.5em+10px)] flex justify-between text-[11px] text-ink-2">
        <span>{r[0]}</span>
        <span>{r[Math.floor(r.length / 2)]}</span>
        <span>{r[r.length - 1]} (corte)</span>
      </div>
    </div>
  );
}

export default async function FichaOperacional({ params }: PageProps<"/operacao/clientes/[id]">) {
  const f = fichaOperacional(Number((await params).id));
  if (!f) notFound();
  const m = f.mobilizacao;
  const maxCat = Math.max(1, ...f.categorias.map((c) => c.n));
  const corScore = f.faixa === "VERDE" ? "var(--ink)" : FAIXA_COR[f.faixa];
  const nav = "inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm hover:bg-surface-2";

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 border-b border-line pb-3">
        <Link href="/operacao" className={nav}>
          <ArrowLeft size={15} aria-hidden /> Fila
        </Link>
        {f.vizinhos.anterior ? (
          <ClienteLink href={`/operacao/clientes/${f.vizinhos.anterior}`} className={nav}>
            <ChevronLeft size={15} aria-hidden /> Anterior
          </ClienteLink>
        ) : null}
        {f.vizinhos.proximo ? (
          <ClienteLink href={`/operacao/clientes/${f.vizinhos.proximo}`} className={nav}>
            Próximo <ChevronRight size={15} aria-hidden />
          </ClienteLink>
        ) : null}
        <span className="text-sm text-ink-2">
          {f.vizinhos.posicao} de {f.vizinhos.total} na fila
        </span>
      </div>

      <h1 className="mt-5 text-2xl font-semibold tracking-tight md:text-3xl">{f.nome}</h1>
      <p className="mt-1 text-sm text-ink-2">
        {f.empresa} · {f.segmento} · {f.local} · {f.nPontos} {f.nPontos === 1 ? "ponto" : "pontos"} · {brl(f.valorMensal)}/mês · vigência{" "}
        {data(f.vigencia.fim)} ({vigenciaTexto(f.vigencia.status, f.vigencia.dias)})
      </p>

      <Reveal className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,4fr)_minmax(0,6fr)]">
        <section className="h-fit rounded-xl bg-surface-2 p-6 lg:sticky lg:top-4" aria-label="Diagnóstico">
          <div className="flex items-end gap-4">
            <div className="tabular text-8xl font-semibold leading-none tracking-tight" style={{ color: corScore }}>
              {f.score}
            </div>
            <div className="pb-1">
              <FaixaBadge faixa={f.faixa} size="lg" pulse />
              <div className="mt-2 text-sm">
                {f.faixa === "VERDE" ? "Sem motivo de alerta" : <>Motivo principal: <PerfilChip perfil={f.perfil} /></>}
              </div>
            </div>
          </div>
          <Regua f={f} />

          <h2 className="mt-6 mb-2 text-sm font-semibold">Evidências por área</h2>
          <ul className="space-y-1.5">
            {f.categorias.map((c) => (
              <li key={c.categoria} className="grid grid-cols-[8.5em_minmax(0,1fr)_2em] items-center gap-2.5 text-sm">
                <span>{c.categoria}</span>
                <span className="h-2.5 overflow-hidden rounded-sm bg-surface">
                  <span className="block h-full origin-left rounded-sm" style={{ background: COR_CATEGORIA[c.categoria], transform: `scaleX(${c.n / maxCat})` }} />
                </span>
                <b className="tabular text-right">{c.n}</b>
              </li>
            ))}
          </ul>

          {m && (
            <div className="mt-6 rounded-lg border border-border bg-surface p-4">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <Siren size={16} style={{ color: "var(--st-critical)" }} aria-hidden />
                <span className="font-semibold">{m.tipo === "preventivo" ? "Alerta preventivo" : "Alerta multi-setor"}</span>
                <span className="text-ink-2">· líder</span> <DonoTag dono={m.setorLider} />
              </div>
              <p className="mt-1.5 text-xs text-ink-2">
                {m.motivoLider}. <b className="text-ink">SLA de triagem 24h: até {dataHora(m.prazo)}</b> (alerta em {dataHora(m.alertaEm)}).
              </p>
              <div className="mt-3">
                <DisparoAlerta
                  prazo={dataHora(m.prazo)}
                  setores={SETORES.map((s) => ({ setor: s, papel: m.papeis[s], notificado: m.notificados.includes(s), lider: s === m.setorLider }))}
                />
              </div>
            </div>
          )}
        </section>

        <div className="grid gap-6">
          <Card title="Por que esse score" subtitle="Fatos registrados no Zabbix, Bitrix24 e Omie até a data de corte">
            <p className="text-sm leading-relaxed">{f.interpretacao}</p>
            {(f.agravantes.length > 0 || f.cancelamento) && (
              <div className="mt-3 space-y-1.5">
                {f.cancelamento && <div className="rounded-md border-2 px-3 py-1.5 text-sm font-medium" style={{ borderColor: "var(--st-critical)" }}>Pedido de cancelamento em andamento no Bitrix24</div>}
                {f.agravantes.map((a) => (
                  <div key={a} className="rounded-md border-2 px-3 py-1.5 text-sm font-medium" style={{ borderColor: "var(--st-serious)" }}>
                    {a}
                  </div>
                ))}
              </div>
            )}
            <ul className="mt-4 divide-y divide-line">
              {f.evidencias.map((e, i) => (
                <li key={i} className="grid grid-cols-[6.5em_minmax(0,1fr)] gap-3 py-2 text-sm">
                  <span>
                    <Fonte fonte={e.fonte} />
                    <span className="block text-[11px] text-ink-2">{e.categoria}</span>
                  </span>
                  <span className="leading-snug">{e.texto}</span>
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Ação sugerida" subtitle="Playbook com dono e prazo; marque o que foi feito e registre o contato">
            <ActionChecklist clienteId={f.id} acoes={f.acoes} />
            <RegistroAcao clienteId={f.id} />
          </Card>
        </div>
      </Reveal>

      <Reveal className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card
          title="Contato proativo (Bitrix24)"
          subtitle={f.pontoAfetado ? `Ponto afetado: ${f.pontoAfetado}. Envio depende de aprovação do Comercial.` : "Envio depende de aprovação do Comercial."}
        >
          {f.comunicacao ? <ComunicacaoProativa com={f.comunicacao} /> : <p className="text-sm text-ink-2">Cliente Verde sem alerta: nenhum rascunho de mensagem gerado.</p>}
        </Card>

        <Card title="Pontos afetados" subtitle={`${f.nPontos} ponto(s) ativo(s); os 15 mais críticos`}>
          {(f.incidentesAbertos.length > 0 || f.radar.length > 0) && (
            <div className="mb-4 space-y-1.5 text-sm">
              {f.incidentesAbertos.map((x, i) => (
                <div key={`i${i}`} className="flex gap-2">
                  <MapPin size={15} className="mt-0.5 shrink-0" style={{ color: "var(--st-critical)" }} aria-hidden />
                  <span>
                    <b>{x.ponto}</b>: {x.nome} (sev. {x.severidade}) ativo desde {dataHora(x.desde)} · {duracao(x.duracaoMin)}
                  </span>
                </div>
              ))}
              {f.radar.map((r) => (
                <div key={r.ponto} className="flex gap-2">
                  <Radar size={15} className="mt-0.5 shrink-0 text-accent" aria-hidden />
                  <span>
                    <b>{r.ponto}</b> ({r.municipio}): {r.alarmes} alarmes e {r.chamados} chamado(s) em 14 dias · {r.alarme}
                  </span>
                </div>
              ))}
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-ink-2">
                <tr className="border-b border-line">
                  <th className="py-2 pr-3 font-medium">Ponto</th>
                  <th className="py-2 pr-3 font-medium">Faixa</th>
                  <th className="py-2 pr-3 text-right font-medium">Alarmes 30d</th>
                  <th className="py-2 text-right font-medium">Abertos</th>
                </tr>
              </thead>
              <tbody>
                {f.pontos.slice(0, 15).map((p, i) => (
                  <RevealRow key={p.id} index={i} className="border-b border-line last:border-b-0">
                    <td className="py-2 pr-3">
                      {p.nome}
                      <span className="block text-xs text-ink-2">{p.municipio} · SLA {duracao(p.slaMin)}</span>
                    </td>
                    <td className="py-2 pr-3"><FaixaBadge faixa={p.faixa} score={p.score} /></td>
                    <td className="tabular py-2 pr-3 text-right">{int(p.incidentes30d)}</td>
                    <td className="tabular py-2 text-right text-xs">
                      {p.incidentesAbertos} incid. · {p.chamadosAbertos} ch.
                    </td>
                  </RevealRow>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </Reveal>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <Card title="Sinais por semana" subtitle="Últimas 13 semanas até o corte · passe o mouse nas barras">
          <SinaisSemana f={f} />
        </Card>
        <Card title="Faturas recentes (Omie)" subtitle={f.financeiro.titulos ? `${f.financeiro.titulos} título(s) em atraso · ${brl(f.financeiro.valor)} · maior atraso ${f.financeiro.maiorAtraso} dias` : "Nenhum título em atraso no corte"}>
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-ink-2">
              <tr className="border-b border-line">
                <th className="py-2 pr-3 font-medium">Vencimento</th>
                <th className="py-2 pr-3 font-medium">Nota</th>
                <th className="py-2 pr-3 text-right font-medium">Atraso</th>
                <th className="py-2 font-medium">Situação</th>
              </tr>
            </thead>
            <tbody>
              {f.faturas.map((x) => (
                <tr key={x.nf + x.vencimento} className="border-b border-line last:border-b-0">
                  <td className="py-2 pr-3">{data(x.vencimento)}</td>
                  <td className="py-2 pr-3">{x.nf}<span className="block text-xs text-ink-2">{brl(x.valor)}</span></td>
                  <td className="tabular py-2 pr-3 text-right" style={x.atraso > 5 ? { color: "var(--st-critical)", fontWeight: 600 } : undefined}>{x.atraso} d</td>
                  <td className="py-2" style={x.aberta ? { color: "var(--st-critical)", fontWeight: 600 } : undefined}>{x.situacao}</td>
                </tr>
              ))}
              {f.faturas.length === 0 && (
                <tr><td colSpan={4} className="py-3 text-ink-2">Sem faturas no período</td></tr>
              )}
            </tbody>
          </table>
        </Card>
      </div>

      <Card className="mt-6" title="Últimos eventos" subtitle="Zabbix, Bitrix24 e Omie em ordem cronológica inversa">
        <ul className="divide-y divide-line">
          {f.eventos.map((e, i) => (
            <li key={i} className="grid grid-cols-[8.5em_6.5em_minmax(0,1fr)] gap-3 py-2 text-sm">
              <span className="tabular text-ink-2">{dataHora(e.t)}</span>
              <Fonte fonte={e.fonte} />
              <span className={e.destaque ? "font-medium" : ""}>{e.texto}</span>
            </li>
          ))}
          {f.eventos.length === 0 && <li className="py-3 text-sm text-ink-2">Nenhum evento nos últimos 90 dias</li>}
        </ul>
      </Card>
    </div>
  );
}
