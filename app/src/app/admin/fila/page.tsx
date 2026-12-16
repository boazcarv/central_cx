import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, CircleSlash, Radar } from "lucide-react";
import Link from "next/link";

import { ClienteLink } from "@/components/ClienteLink";

import { Filters } from "@/components/Filters";
import { DonoTag, FaixaBadge, PageHeader, PerfilChip, PulsoUrgencia } from "@/components/ui";
import { filtrarClientes, linhaFila, ordenar, parseFiltros, parseOrdem, resumir, type Ordem } from "@/lib/data";
import { brl, brlK, data, dataHora, int, vigenciaTexto } from "@/lib/format";

const POR_PAGINA = 50;

export default async function Fila({ searchParams }: PageProps<"/admin/fila">) {
  const sp = await searchParams;
  const f = parseFiltros(sp);
  const { ordem, dir, pagina } = parseOrdem(sp);
  const filtrados = filtrarClientes(f);
  const r = resumir(filtrados);
  const ordenados = ordenar(filtrados, ordem, dir);
  const paginas = Math.max(1, Math.ceil(ordenados.length / POR_PAGINA));
  const atual = Math.min(pagina, paginas);
  const linhas = ordenados.slice((atual - 1) * POR_PAGINA, atual * POR_PAGINA).map(linhaFila);

  const base: Record<string, string> = {};
  for (const [k, v] of Object.entries({ ...f, ordem, dir })) if (v) base[k] = String(v);
  const href = (patch: Record<string, string | undefined>) => {
    const s = new URLSearchParams();
    for (const [k, v] of Object.entries({ ...base, ...patch })) if (v) s.set(k, v);
    return `/admin/fila?${s}`;
  };
  const ordHref = (o: Ordem) => {
    const padraoAsc = o === "prazo" || o === "vigencia";
    const novoDir = ordem === o ? (dir === "asc" ? "desc" : "asc") : padraoAsc ? "asc" : "desc";
    return href({ ordem: o, dir: novoDir, pagina: undefined });
  };
  const SortTh = ({ o, children, className = "" }: { o: Ordem; children: React.ReactNode; className?: string }) => {
    const Icon = ordem !== o ? ArrowUpDown : dir === "asc" ? ArrowUp : ArrowDown;
    return (
      <th className={`px-3 py-2 font-medium ${className}`} aria-sort={ordem === o ? (dir === "asc" ? "ascending" : "descending") : "none"}>
        <Link href={ordHref(o)} className={`inline-flex items-center gap-1 hover:text-ink ${ordem === o ? "text-ink" : ""}`} scroll={false}>
          {children}
          <Icon size={12} aria-hidden />
        </Link>
      </th>
    );
  };

  return (
    <>
      <PageHeader
        title="Fila Priorizada · Triagem 24h"
        subtitle={`${int(filtrados.length)} clientes · ${int(r.clientesEmRisco)} em Vermelho/Crítico · MRR em risco ${brlK(r.mrrEmRisco)} · alertas para NOC, Comercial, Projetos e Financeiro com triagem em 24h`}
      >
        <Filters campos={["q", "empresa", "segmento", "perfil", "faixa", "lider", "proativo"]} valores={f} preservar={{ ordem, dir }} />
      </PageHeader>

      <div className="card overflow-x-auto">
        <table className="w-full min-w-[1080px] table-fixed text-sm">
          <thead className="border-b border-line text-left text-xs text-ink-2">
            <tr>
              <th className="w-[23%] px-3 py-2 font-medium">Cliente</th>
              <SortTh o="score" className="w-[178px]">
                Score · perfil
              </SortTh>
              <th className="px-3 py-2 font-medium">Motivo resumido</th>
              <SortTh o="vigencia" className="w-[140px]">
                Vigência
              </SortTh>
              <SortTh o="valor" className="w-[112px] text-right">
                Valor mensal
              </SortTh>
              <SortTh o="prazo" className="w-[22%]">
                Próxima ação
              </SortTh>
            </tr>
          </thead>
          <tbody className="tabular">
            {linhas.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-10 text-center text-ink-2">
                  <CircleSlash className="mx-auto mb-2" size={20} aria-hidden />
                  Nenhum cliente com esses filtros.
                </td>
              </tr>
            )}
            {linhas.map((l, i) => (
              <tr key={l.id} className="border-b border-line align-top last:border-0 hover:bg-surface-2">
                <td className="px-3 py-2.5">
                  <ClienteLink href={`/admin/clientes/${l.id}`} className="block truncate font-medium hover:underline" title={l.nome}>
                    <span className="mr-1 text-xs font-normal text-ink-2">{(atual - 1) * POR_PAGINA + i + 1}.</span>
                    {l.nome}
                  </ClienteLink>
                  <div className="truncate text-xs text-ink-2">
                    {l.segmento} · {l.empresa} · #{l.id}
                    {l.cancelamento_em_andamento && <span className="ml-1 font-medium text-ink">· cancel. parcial em curso</span>}
                  </div>
                  {l.atendimento_proativo && (
                    <span className="mt-1 inline-flex items-center gap-1 rounded-md bg-surface-2 px-1.5 py-0.5 text-xs font-medium" title="Concentração recente de alarmes Zabbix e chamados: abordar antes de o cliente reclamar">
                      <Radar size={12} aria-hidden /> Atendimento proativo <PulsoUrgencia cor="var(--cat-1)" />
                    </span>
                  )}
                </td>
                <td className="px-3 py-2.5">
                  <FaixaBadge faixa={l.faixa} score={l.score} pulse />
                  <div className="mt-1">
                    <PerfilChip perfil={l.perfil} />
                  </div>
                </td>
                <td className="px-3 py-2.5 text-xs leading-relaxed">
                  <span className="line-clamp-2" title={l.motivo}>
                    {l.motivo}
                  </span>
                </td>
                <td className="px-3 py-2.5 text-xs whitespace-nowrap">
                  <div>{data(l.vigencia_fim)}</div>
                  <div className={l.vigencia_status === "a_vencer_90d" ? "font-medium" : "text-ink-2"}>
                    {vigenciaTexto(l.vigencia_status, l.dias_para_vigencia_fim)}
                  </div>
                </td>
                <td className="px-3 py-2.5 text-right whitespace-nowrap">{brl(l.valor_mensal)}</td>
                <td className="px-3 py-2.5 text-xs">
                  {l.proxima_acao ? (
                    <>
                      <div className="flex items-center gap-2">
                        <DonoTag dono={l.proxima_acao.dono} />
                        <span className="font-medium whitespace-nowrap">até {data(l.proxima_acao.prazo)}</span>
                        {l.n_acoes > 1 && <span className="text-ink-2">+{l.n_acoes - 1}</span>}
                      </div>
                      <div className="mt-1 truncate text-ink-2" title={l.proxima_acao.acao}>
                        {l.proxima_acao.acao}
                      </div>
                      {l.setor_lider && l.prazo_triagem && (
                        <div className="mt-1 truncate text-ink-2" title="Os 4 setores são notificados; o líder conduz a triagem">
                          Líder: <span className="font-medium text-ink">{l.setor_lider}</span> · triagem até {dataHora(l.prazo_triagem)}
                        </div>
                      )}
                    </>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {paginas > 1 && (
        <nav className="mt-4 flex items-center justify-between text-sm" aria-label="Paginação">
          <span className="text-ink-2">
            Página {atual} de {paginas}
          </span>
          <div className="flex gap-2">
            <PagLink href={atual > 1 ? href({ pagina: String(atual - 1) }) : undefined}>
              <ChevronLeft size={14} /> Anterior
            </PagLink>
            <PagLink href={atual < paginas ? href({ pagina: String(atual + 1) }) : undefined}>
              Próxima <ChevronRight size={14} />
            </PagLink>
          </div>
        </nav>
      )}
    </>
  );
}

function PagLink({ href, children }: { href?: string; children: React.ReactNode }) {
  const cls = "inline-flex h-8 items-center gap-1 rounded-lg border border-border bg-surface px-3";
  return href ? (
    <Link href={href} className={`${cls} hover:bg-surface-2`}>
      {children}
    </Link>
  ) : (
    <span className={`${cls} opacity-40`} aria-disabled>
      {children}
    </span>
  );
}
