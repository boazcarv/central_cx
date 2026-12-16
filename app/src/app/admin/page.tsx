import {
  AlertOctagon,
  ArrowRight,
  BellRing,
  Building2,
  CircleDollarSign,
  Flame,
  Radar,
  RadioTower,
  Receipt,
  Rocket,
  TrendingDown,
  Users,
} from "lucide-react";
import Link from "next/link";

import { ClienteLink } from "@/components/ClienteLink";

import { FaixaBars } from "@/components/charts/FaixaBars";
import { PerfilFaixaStack } from "@/components/charts/PerfilFaixaStack";
import { Filters } from "@/components/Filters";
import { MapaDores } from "@/components/MapaDores";
import { AnimatedNumber as N } from "@/components/motion/AnimatedNumber";
import { PilotoImpacto } from "@/components/PilotoImpacto";
import { Card, DonoTag, FaixaBadge, PageHeader, PerfilChip, StatTile } from "@/components/ui";
import { basePiloto, EM_ALERTA, filtrarClientes, getSnapshot, mapaDores, parseFiltros, resumir, resumoMobilizacao } from "@/lib/data";
import { brl, brlK, data, dataHora, DONO_COR, duracao, FAIXA_COR, FAIXA_ROTULO, int, pct } from "@/lib/format";
import { FAIXAS, PERFIS, SETORES, type Cliente } from "@/lib/types";

const LIMIAR_AMARELO = 35;
const LIMIAR_VERMELHO = 55;
const LIMIAR_CRITICO = 75;

function qs(base: Record<string, string | undefined>, extra: Record<string, string>) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries({ ...base, ...extra })) if (v) sp.set(k, v);
  return sp.toString();
}

export default async function PainelExecutivo({ searchParams }: PageProps<"/admin">) {
  const sp = await searchParams;
  const f = parseFiltros(sp);
  const filtros = { empresa: f.empresa, segmento: f.segmento, perfil: f.perfil };
  const clientes = filtrarClientes(filtros);
  const r = resumir(clientes);
  const { meta } = getSnapshot();

  const faixaData = FAIXAS.map((fx) => ({ faixa: fx, ...r.porFaixa[fx] }));
  const perfilData = PERFIS.map((p) => ({ perfil: p, ...r.perfilXFaixa[p] }));

  // Prevenção NOC: ignora o filtro de perfil (o card é sempre sobre o perfil Técnico).
  const base = filtrarClientes({ ...filtros, perfil: undefined });
  const tecAmarelo = base.filter((c) => c.perfil === "Técnico" && c.faixa === "AMARELO").sort((a, b) => b.score - a.score);
  const tecObservacao = base
    .filter((c) => c.perfil === "Técnico" && c.faixa === "VERDE" && c.score >= 30)
    .sort((a, b) => b.score - a.score);
  const incidentesAtivos = base.flatMap((c) => c.incidentes_abertos.map((i) => ({ ...i, cliente: c })));

  const top = clientes.slice(0, 8); // snapshot já vem ordenado por score

  const emAlerta = clientes.filter((c) => EM_ALERTA.includes(c.faixa));
  const piloto = basePiloto(clientes);
  const mob = resumoMobilizacao(clientes);
  const dores = mapaDores(emAlerta);
  const radar = clientes
    .filter((c) => c.atendimento_proativo)
    .sort((a, b) => b.radar_proativo[0].incidentes - a.radar_proativo[0].incidentes || b.score - a.score);
  const radarSemAtraso = radar.filter((c) => c.financeiro.titulos_atrasados === 0).length;
  const maxLider = Math.max(...SETORES.map((s) => mob.porLider[s].clientes), 1);

  return (
    <>
      <PageHeader
        title="Painel Executivo"
        subtitle={`Risco de pedido de cancelamento nos ${meta.horizonte_dias} dias após ${data(meta.data_corte)} · ${int(r.clientes)} clientes ativos`}
      >
        <Filters campos={["empresa", "segmento", "perfil"]} valores={filtros} />
      </PageHeader>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Clientes ativos" icon={<Users size={14} />} value={<N value={r.clientes} />} hint={<><N value={r.pontos} /> pontos ativos</>} />
        <StatTile label="MRR da carteira" icon={<Building2 size={14} />} value={<N value={r.mrr} format="brlK" />} hint="mensalidade da última NFCom" />
        <StatTile
          label="MRR em risco"
          icon={<CircleDollarSign size={14} />}
          value={<N value={r.mrrEmRisco} format="brlK" />}
          hint={`${int(r.clientesEmRisco)} clientes Vermelho/Crítico · ${pct(r.mrr ? r.mrrEmRisco / r.mrr : 0)}`}
        />
        <StatTile
          label="Perda esperada (90d)"
          icon={<TrendingDown size={14} />}
          value={<N value={r.mrrEsperado} format="brlK" />}
          hint="Σ MRR × probabilidade"
        />
        <StatTile
          label="Incidentes ativos no corte"
          icon={<RadioTower size={14} />}
          value={<N value={r.incidentesAbertos} />}
          hint="Zabbix r_eventid = 0"
        />
        <StatTile
          label="Boletos em atraso"
          icon={<Receipt size={14} />}
          value={<N value={r.titulosAtrasados} />}
          hint={<N value={r.valorAtrasado} format="brl" />}
        />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Card
          className="xl:col-span-3"
          title={
            <span className="flex items-center gap-2">
              <Rocket size={16} aria-hidden /> Impacto do Piloto
            </span>
          }
          subtitle="Quantos cancelamentos são evitados e quanto MRR/ARR é preservado ao reter uma parte dos clientes em risco (Amarelo, Vermelho e Crítico)"
        >
          <PilotoImpacto base={piloto} />
        </Card>

        <Card
          className="xl:col-span-2"
          title={
            <span className="flex items-center gap-2">
              <BellRing size={16} aria-hidden /> Mobilização multi-setor
            </span>
          }
          subtitle={`Cada cliente em risco gera um alerta no Bitrix24 para os 4 setores, com triagem em ${meta.sla_triagem_horas}h e um setor líder conforme o perfil`}
          action={
            <Link href={`/admin/arquitetura`} className="text-xs text-accent hover:underline">
              Ver payload
            </Link>
          }
        >
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-lg bg-surface-2 p-3">
              <div className="text-xs text-ink-2">Alertas de risco</div>
              <div className="text-2xl font-semibold"><N value={mob.risco} /></div>
              <div className="text-xs text-ink-2">NOC + Comercial + Projetos + Financeiro</div>
            </div>
            <div className="rounded-lg bg-surface-2 p-3">
              <div className="text-xs text-ink-2">Alertas preventivos</div>
              <div className="text-2xl font-semibold"><N value={mob.preventivo} /></div>
              <div className="text-xs text-ink-2">clientes Verde no radar (NOC + Comercial)</div>
            </div>
          </div>
          <div className="mt-4 text-xs text-ink-2">Setor líder da triagem (clientes em risco)</div>
          <ul className="mt-2 space-y-2">
            {SETORES.map((s) => {
              const papel = meta.setores.find((x) => x.setor === s)?.papel;
              return (
                <li key={s} className="text-xs">
                  <div className="flex items-baseline justify-between gap-2">
                    <Link href={`/admin/fila?${qs(filtros, { lider: s })}`} className="hover:underline">
                      <span className="font-medium">{s}</span> <span className="text-ink-2">· {papel}</span>
                    </Link>
                    <span className="tabular whitespace-nowrap text-ink-2">
                      {int(mob.porLider[s].clientes)} cli. · {brlK(mob.porLider[s].mrr)}
                    </span>
                  </div>
                  <div className="mt-1 h-1.5 rounded-full bg-surface-2">
                    <div className="h-1.5 rounded-full" style={{ width: `${(100 * mob.porLider[s].clientes) / maxLider}%`, background: DONO_COR[s] }} />
                  </div>
                </li>
              );
            })}
          </ul>
          <p className="mt-3 text-xs text-ink-2">
            Alerta emitido no corte; prazo de triagem: <span className="font-medium text-ink">{dataHora(mob.prazo)}</span>. Técnico agudo → NOC, Técnico
            crônico → Projetos, Financeiro → Financeiro, Relacionamento → Comercial; no Misto lidera a fonte de maior peso.
          </p>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card title="Distribuição por faixa" subtitle="Quantidade de clientes e MRR mensal por faixa de score">
          <div className="grid gap-4">
            <div>
              <div className="mb-1 text-xs text-ink-2">Clientes</div>
              <FaixaBars data={faixaData} medida="clientes" total={r.clientes} />
            </div>
            <div>
              <div className="mb-1 text-xs text-ink-2">MRR (R$/mês)</div>
              <FaixaBars data={faixaData} medida="mrr" total={r.mrr} />
            </div>
          </div>
          <ul className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4" aria-label="Legenda das faixas de risco">
            {(
              [
                ["VERDE", `< ${LIMIAR_AMARELO}`, "Operação estável"],
                ["AMARELO", `${LIMIAR_AMARELO} – ${LIMIAR_VERMELHO - 1}`, "Atenção preventiva"],
                ["VERMELHO", `${LIMIAR_VERMELHO} – ${LIMIAR_CRITICO - 1}`, "Risco alto de churn"],
                ["VERMELHO CRÍTICO", `≥ ${LIMIAR_CRITICO}`, "Ação imediata (24h)"],
              ] as const
            ).map(([fx, faixaScore, desc]) => (
              <li
                key={fx}
                className="rounded-lg border border-border bg-surface-2 px-2.5 py-2 text-xs"
                style={{ borderLeft: `3px solid ${FAIXA_COR[fx]}` }}
              >
                <div className="flex items-baseline justify-between gap-1.5">
                  <span className="flex items-center gap-1.5 font-medium text-ink">
                    <span className="size-2 shrink-0 rounded-full" style={{ background: FAIXA_COR[fx] }} aria-hidden />
                    {FAIXA_ROTULO[fx]}
                  </span>
                  <span className="tabular text-ink-2">{faixaScore}</span>
                </div>
                <div className="mt-0.5 text-ink-2">{desc}</div>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Perfil dominante × faixa" subtitle="Clientes acima do Verde por perfil; clique na matriz para abrir a fila filtrada">
          <PerfilFaixaStack data={perfilData} />
          <table className="tabular mt-3 w-full text-xs">
            <thead>
              <tr className="text-ink-2">
                <th className="py-1 text-left font-normal">Perfil</th>
                {FAIXAS.map((fx) => (
                  <th key={fx} className="py-1 text-right font-normal">
                    {FAIXA_ROTULO[fx]}
                  </th>
                ))}
                <th className="py-1 text-right font-normal">Total</th>
              </tr>
            </thead>
            <tbody>
              {PERFIS.map((p) => (
                <tr key={p} className="border-t border-line">
                  <td className="py-1.5">
                    <PerfilChip perfil={p} />
                  </td>
                  {FAIXAS.map((fx) => (
                    <td key={fx} className="py-1.5 text-right">
                      {r.perfilXFaixa[p][fx] ? (
                        <Link className="hover:underline" href={`/admin/fila?${qs(filtros, { perfil: p, faixa: fx })}`}>
                          {r.perfilXFaixa[p][fx]}
                        </Link>
                      ) : (
                        <span className="text-ink-2">0</span>
                      )}
                    </td>
                  ))}
                  <td className="py-1.5 text-right font-medium">{FAIXAS.reduce((s, fx) => s + r.perfilXFaixa[p][fx], 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Card
          className="xl:col-span-3"
          title={
            <span className="flex items-center gap-2">
              <RadioTower size={16} style={{ color: "var(--cat-1)" }} aria-hidden /> Prevenção NOC
            </span>
          }
          subtitle="Clientes de perfil Técnico em Amarelo: o problema ainda é só de rede — agir antes que vire Misto/Vermelho."
          action={
            <Link href={`/admin/fila?${qs({ empresa: f.empresa, segmento: f.segmento }, { perfil: "Técnico", faixa: "AMARELO" })}`} className="text-xs text-accent hover:underline">
              Abrir na fila
            </Link>
          }
        >
          {tecAmarelo.length === 0 ? (
            <p className="text-sm text-ink-2">Nenhum cliente Técnico em Amarelo com os filtros atuais.</p>
          ) : (
            <ul className="divide-y divide-line">
              {tecAmarelo.map((c) => (
                <NocItem key={c.id} c={c} />
              ))}
            </ul>
          )}
          {tecObservacao.length > 0 && (
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer text-xs text-ink-2">
                Em observação: {tecObservacao.length} Técnico(s) em Verde com score ≥ 30 (a menos de 5 pontos do Amarelo)
              </summary>
              <ul className="mt-2 divide-y divide-line">
                {tecObservacao.map((c) => (
                  <NocItem key={c.id} c={c} />
                ))}
              </ul>
            </details>
          )}
          {incidentesAtivos.length > 0 && (
            <div className="mt-4 rounded-lg bg-surface-2 p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-medium">
                <AlertOctagon size={14} style={{ color: "var(--st-critical)" }} aria-hidden /> Incidentes ainda abertos no corte
              </div>
              <ul className="space-y-1 text-xs">
                {incidentesAtivos.map((i) => (
                  <li key={i.eventid} className="flex flex-wrap items-center justify-between gap-2">
                    <ClienteLink href={`/admin/clientes/${i.cliente.id}`} className="hover:underline">
                      {i.ponto}
                    </ClienteLink>
                    <span className="text-ink-2">
                      {i.name} · sev. {i.severity} · {duracao(i.duracao_min)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>

        <div className="flex flex-col gap-4 xl:col-span-2">
        <Card
          className="xl:col-span-2"
          title={
            <span className="flex items-center gap-2">
              <Radar size={16} style={{ color: "var(--cat-1)" }} aria-hidden /> Radar de Atendimento Proativo
            </span>
          }
          subtitle={`Concentração de alarmes Zabbix e chamados no mesmo ponto nos últimos ${meta.radar_proativo.janela_dias} dias, mesmo sem atraso no Omie: abordar antes de o cliente reclamar`}
          action={
            <Link href={`/admin/fila?${qs(filtros, { proativo: "1" })}`} className="text-xs text-accent hover:underline">
              Abrir na fila
            </Link>
          }
        >
          <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
            <span>
              <N className="text-lg font-semibold" value={radar.length} /> <span className="text-ink-2">clientes</span>
            </span>
            <span>
              <N className="text-lg font-semibold" value={radarSemAtraso} /> <span className="text-ink-2">sem atraso no Omie</span>
            </span>
            <span>
              <N className="text-lg font-semibold" value={radar.filter((c) => c.faixa === "VERDE").length} />{" "}
              <span className="text-ink-2">ainda Verdes</span>
            </span>
          </div>
          {radar.length === 0 ? (
            <p className="text-sm text-ink-2">Nenhum cliente no radar com os filtros atuais.</p>
          ) : (
            <ul className="max-h-[360px] divide-y divide-line overflow-y-auto pr-1">
              {radar.map((c) => {
                const p = c.radar_proativo[0];
                return (
                  <li key={c.id} className="py-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <ClienteLink href={`/admin/clientes/${c.id}`} className="truncate text-sm font-medium hover:underline">
                        {c.nome}
                      </ClienteLink>
                      <FaixaBadge faixa={c.faixa} score={c.score} />
                    </div>
                    <div className="tabular mt-1 text-xs text-ink-2">
                      {p.ponto_curto} ({p.municipio}) · {p.incidentes} alarmes · {p.chamados} chamado(s)
                      {p.incidentes_abertos > 0 && <span className="font-medium text-ink"> · incidente ativo</span>}
                      {c.radar_proativo.length > 1 && <> · +{c.radar_proativo.length - 1} ponto(s)</>}
                    </div>
                    <div className="mt-0.5 text-xs text-ink-2">
                      {p.alarme_principal}
                      {c.financeiro.titulos_atrasados === 0 ? " · Omie em dia" : ` · ${c.financeiro.titulos_atrasados} título(s) em atraso`}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
        <Card
          title="Prioridades do dia"
          subtitle="Maiores scores com os filtros atuais"
          action={
            <Link href={`/admin/fila?${qs(filtros, {})}`} className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
              Fila completa <ArrowRight size={12} />
            </Link>
          }
        >
          <ul className="divide-y divide-line">
            {top.map((c) => (
              <li key={c.id} className="py-2.5">
                <div className="flex items-center justify-between gap-2">
                  <ClienteLink href={`/admin/clientes/${c.id}`} className="truncate text-sm font-medium hover:underline">
                    {c.nome}
                  </ClienteLink>
                  <FaixaBadge faixa={c.faixa} score={c.score} />
                </div>
                <div className="mt-1 flex items-center gap-2 text-xs text-ink-2">
                  <PerfilChip perfil={c.perfil} muted />
                  <span className="truncate">{c.motivo_resumido}</span>
                </div>
              </li>
            ))}
          </ul>
        </Card>

        </div>
      </div>

      <div className="mt-4">
        <Card
          title={
            <span className="flex items-center gap-2">
              <Flame size={16} aria-hidden /> Mapa de Dores Recorrentes
            </span>
          }
          subtitle={`Problemas técnicos e de suporte dos ${int(emAlerta.length)} clientes em risco nos últimos 90 dias, para orientar melhorias internas de serviço`}
        >
          <MapaDores chamados={dores.chamados} zabbix={dores.zabbix} clientes={dores.clientes} />
        </Card>

      </div>
    </>
  );
}

function NocItem({ c }: { c: Cliente }) {
  const m = c.metricas["90d"];
  const m30 = c.metricas["30d"];
  const pior = [...c.pontos].sort((a, b) => b.metricas["90d"].incidentes - a.metricas["90d"].incidentes)[0];
  const acaoNoc = c.acoes.find((a) => a.dono === "NOC");
  return (
    <li className="grid gap-2 py-3 md:grid-cols-[1fr_auto]">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <ClienteLink href={`/admin/clientes/${c.id}`} className="text-sm font-medium hover:underline">
            {c.nome}
          </ClienteLink>
          <FaixaBadge faixa={c.faixa} score={c.score} />
          <span className="text-xs text-ink-2">
            {c.faixa === "AMARELO" ? `${Math.ceil(LIMIAR_VERMELHO - c.score)} pts do Vermelho` : `${Math.ceil(LIMIAR_AMARELO - c.score)} pts do Amarelo`}
          </span>
        </div>
        <div className="tabular mt-1 text-xs text-ink-2">
          {int(m.incidentes)} incidentes/90d ({int(m30.incidentes)} em 30d) · {int(m.incidentes_sev5)} indisponibilidades · {duracao(m.indisponibilidade_min)} fora do ar
          {pior && pior.metricas["90d"].incidentes > 0 && <> · pior ponto: {pior.nome.split(" - ").slice(1).join(" - ") || pior.nome}</>}
        </div>
      </div>
      {acaoNoc && (
        <div className="flex items-start gap-2 text-xs md:max-w-[260px]">
          <DonoTag dono="NOC" />
          <span className="text-ink-2">
            até {data(acaoNoc.prazo)} — {acaoNoc.acao.split(" (")[0]}
          </span>
        </div>
      )}
    </li>
  );
}
