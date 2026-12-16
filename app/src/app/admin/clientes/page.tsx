import Link from "next/link";

import { ClienteLink } from "@/components/ClienteLink";

import { Filters } from "@/components/Filters";
import { FaixaBadge, PageHeader, PerfilChip } from "@/components/ui";
import { filtrarClientes, parseFiltros } from "@/lib/data";
import { brl } from "@/lib/format";

export default async function Clientes({ searchParams }: PageProps<"/admin/clientes">) {
  const f = parseFiltros(await searchParams);
  const lista = filtrarClientes(f);
  return (
    <>
      <PageHeader title="Raio-X do Cliente" subtitle="Busque um cliente para abrir o drill-down completo">
        <Filters campos={["q", "faixa", "perfil"]} valores={f} />
      </PageHeader>
      <div className="card divide-y divide-line">
        {lista.slice(0, 60).map((c) => (
          <ClienteLink key={c.id} href={`/admin/clientes/${c.id}`} className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-surface-2">
            <div className="min-w-0">
              <div className="truncate text-sm font-medium">{c.nome}</div>
              <div className="text-xs text-ink-2">
                #{c.id} · {c.cnpj} · {c.segmento} · {brl(c.valor_mensal)}/mês
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-3">
              <PerfilChip perfil={c.perfil} />
              <FaixaBadge faixa={c.faixa} score={c.score} />
            </div>
          </ClienteLink>
        ))}
        {lista.length > 60 && <div className="px-4 py-2.5 text-xs text-ink-2">+{lista.length - 60} clientes — refine a busca.</div>}
        {lista.length === 0 && <div className="px-4 py-8 text-center text-sm text-ink-2">Nenhum cliente encontrado.</div>}
      </div>
    </>
  );
}
