import { AlertOctagon, ArrowRight, Building2, CircleDollarSign, RadioTower, Receipt, TrendingDown, Users } from "lucide-react";
import Link from "next/link";

import { FaixaBars } from "@/components/charts/FaixaBars";
import { PerfilFaixaStack } from "@/components/charts/PerfilFaixaStack";
import { Filters } from "@/components/Filters";
import { Card, DonoTag, FaixaBadge, PageHeader, PerfilChip, StatTile } from "@/components/ui";
import { filtrarClientes, getSnapshot, parseFiltros, resumir } from "@/lib/data";
import { brl, brlK, data, duracao, FAIXA_ROTULO, int, pct } from "@/lib/format";
import { FAIXAS, PERFIS, type Cliente } from "@/lib/types";

const LIMIAR_AMARELO = 35;
const LIMIAR_VERMELHO = 55;

function qs(base: Record<string, string | undefined>, extra: Record<string, string>) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries({ ...base, ...extra })) if (v) sp.set(k, v);
  return sp.toString();
}

export default async function PainelExecutivo({ searchParams }: PageProps<"/">) {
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

  return (
    <>
      <PageHeader
        title="Painel Executivo"
        subtitle={`Risco de pedido de cancelamento nos ${meta.horizonte_dias} dias após ${data(meta.data_corte)} · ${int(r.clientes)} clientes ativos`}
      >
        <Filters campos={["empresa", "segmento", "perfil"]} valores={filtros} />
      </PageHeader>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Clientes ativos" icon={<Users size={14} />} value={int(r.clientes)} hint={`${int(r.pontos)} pontos ativos`} />
        <StatTile label="MRR da carteira" icon={<Building2 size={14} />} value={brlK(r.mrr)} hint="mensalidade da última NFCom" />
        <StatTile
          label="MRR em risco"
          icon={<CircleDollarSign size={14} />}
          value={brlK(r.mrrEmRisco)}
          hint={`${int(r.clientesEmRisco)} clientes Vermelho/Crítico · ${pct(r.mrr ? r.mrrEmRisco / r.mrr : 0)}`}
        />
        <StatTile
          label="Perda esperada (90d)"
          icon={<TrendingDown size={14} />}
          value={brlK(r.mrrEsperado)}
          hint="Σ MRR × probabilidade"
        />
        <StatTile
          label="Incidentes ativos no corte"
          icon={<RadioTower size={14} />}
          value={int(r.incidentesAbertos)}
          hint="Zabbix r_eventid = 0"
        />
        <StatTile
          label="Boletos em atraso"
          icon={<Receipt size={14} />}
          value={int(r.titulosAtrasados)}
          hint={brl(r.valorAtrasado)}
        />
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
          <p className="mt-3 text-xs text-ink-2">
            Faixas: Verde &lt; {LIMIAR_AMARELO} ≤ Amarelo &lt; {LIMIAR_VERMELHO} ≤ Vermelho &lt; 75 ≤ Vermelho Crítico. Score = 100·lift/(lift+3), onde
            lift = probabilidade ÷ taxa base ({pct(meta.taxa_base_cliente_90d)}).
          </p>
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
                        <Link className="hover:underline" href={`/fila?${qs(filtros, { perfil: p, faixa: fx })}`}>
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
            <Link href={`/fila?${qs({ empresa: f.empresa, segmento: f.segmento }, { perfil: "Técnico", faixa: "AMARELO" })}`} className="text-xs text-accent hover:underline">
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
                    <Link href={`/clientes/${i.cliente.id}`} className="hover:underline">
                      {i.ponto}
                    </Link>
                    <span className="text-ink-2">
                      {i.name} · sev. {i.severity} · {duracao(i.duracao_min)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>

        <Card
          className="xl:col-span-2"
          title="Prioridades do dia"
          subtitle="Maiores scores com os filtros atuais"
          action={
            <Link href={`/fila?${qs(filtros, {})}`} className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
              Fila completa <ArrowRight size={12} />
            </Link>
          }
        >
          <ul className="divide-y divide-line">
            {top.map((c) => (
              <li key={c.id} className="py-2.5">
                <div className="flex items-center justify-between gap-2">
                  <Link href={`/clientes/${c.id}`} className="truncate text-sm font-medium hover:underline">
                    {c.nome}
                  </Link>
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
          <Link href={`/clientes/${c.id}`} className="text-sm font-medium hover:underline">
            {c.nome}
          </Link>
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
