import type { DorChamado, DorZabbix } from "@/lib/data";
import { duracao, int, pct } from "@/lib/format";
import type { Setor } from "@/lib/types";

import { DonoTag } from "./ui";

/** Melhoria interna sugerida por causa raiz (apoio a decisões de serviço, não ao cliente). */
const MELHORIA: Record<string, { setor: Setor; texto: string }> = {
  "Rompimento de fibra": { setor: "Projetos", texto: "Rota redundante / proteção da última milha nos trechos reincidentes" },
  "Terceiros (operadora)": { setor: "Projetos", texto: "Revisar SLA e alternativa de operadora parceira" },
  "Problema no backbone": { setor: "NOC", texto: "Capacidade e redundância do backbone nos POPs afetados" },
  "Falha de equipamento": { setor: "Projetos", texto: "Plano de troca preventiva de CPE / equipamentos com falha recorrente" },
  "Falha de energia no cliente": { setor: "Comercial", texto: "Ofertar nobreak / orientação de infraestrutura elétrica" },
  Configuração: { setor: "NOC", texto: "Padronizar templates de configuração e checklist de ativação" },
  "Sem defeito constatado": { setor: "NOC", texto: "Melhorar diagnóstico remoto antes de abrir visita" },
};

const MAX_CELULA = 0.85; // intensidade máxima da célula (sequencial, uma matiz)

export function MapaDores({ chamados, zabbix, clientes }: { chamados: DorChamado[]; zabbix: DorZabbix[]; clientes: number }) {
  if (!chamados.length && !zabbix.length) {
    return <p className="text-sm text-ink-2">Sem chamados ou alarmes nos últimos 90 dias para os clientes em risco filtrados.</p>;
  }
  const problemas = ordenarPor(chamados, (d) => d.problema);
  const causas = ordenarPor(chamados, (d) => d.causa);
  const cel = new Map(chamados.map((d) => [`${d.problema}|${d.causa}`, d]));
  const max = Math.max(...chamados.map((d) => d.chamados), 1);
  const totalCh = chamados.reduce((s, d) => s + d.chamados, 0);
  const top = chamados.slice(0, 6);
  const maxTop = top[0]?.chamados ?? 1;
  const porCausa = causas.map((causa) => {
    const ds = chamados.filter((d) => d.causa === causa);
    return {
      causa,
      chamados: ds.reduce((s, d) => s + d.chamados, 0),
      repetidos: ds.reduce((s, d) => s + d.repetidos, 0),
      sla: ds.reduce((s, d) => s + d.slaViolado, 0),
    };
  });
  const maxZ = Math.max(...zabbix.map((z) => z.incidentes), 1);

  return (
    <div className="grid gap-6">
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        {/* Heatmap Problema × Causa raiz */}
        <div className="min-w-0">
          <h3 className="mb-2 text-xs font-medium">
            Chamados Bitrix24 · Problema × Causa raiz <span className="font-normal text-ink-2">({int(totalCh)} chamados de {int(clientes)} clientes)</span>
          </h3>
          <div className="overflow-x-auto">
            <table className="tabular w-full border-separate border-spacing-0.5 text-xs">
              <thead>
                <tr>
                  <th className="sr-only">Problema</th>
                  {causas.map((c) => (
                    <th key={c} className="h-20 min-w-12 align-bottom font-normal text-ink-2">
                      <span className="block max-w-16 text-[11px] leading-tight">{c}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {problemas.map((p) => (
                  <tr key={p}>
                    <th className="pr-2 text-left font-normal whitespace-nowrap text-ink-2">{p}</th>
                    {causas.map((c) => {
                      const d = cel.get(`${p}|${c}`);
                      const v = d?.chamados ?? 0;
                      const k = (v / max) * MAX_CELULA;
                      return (
                        <td
                          key={c}
                          title={
                            d
                              ? `${p} · ${c}: ${d.chamados} chamados, ${d.clientes} clientes, ${d.repetidos} reincidentes, ${d.slaViolado} com SLA violado`
                              : `${p} · ${c}: 0`
                          }
                          className="h-8 rounded text-center"
                          style={{
                            background: v ? `color-mix(in oklab, var(--cat-1) ${Math.round(12 + 100 * k)}%, var(--surface))` : "var(--surface-2)",
                            color: k > 0.5 ? "white" : "var(--ink)",
                          }}
                        >
                          {v || ""}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-1 text-[11px] text-ink-2">Mais escuro = mais chamados. Passe o mouse para ver clientes, reincidência e SLA violado.</p>
        </div>

        {/* Top combinações */}
        <div className="min-w-0">
          <h3 className="mb-2 text-xs font-medium">Dores mais frequentes</h3>
          <ul className="space-y-2.5">
            {top.map((d) => (
              <li key={`${d.problema}|${d.causa}`} className="text-xs">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="truncate">
                    <span className="font-medium">{d.problema}</span> <span className="text-ink-2">· {d.causa}</span>
                  </span>
                  <span className="tabular whitespace-nowrap text-ink-2">
                    {int(d.chamados)} ch. · {int(d.clientes)} cli.
                  </span>
                </div>
                <div className="mt-1 h-1.5 rounded-full bg-surface-2">
                  <div className="h-1.5 rounded-full" style={{ width: `${(100 * d.chamados) / maxTop}%`, background: "var(--cat-1)" }} />
                </div>
                <div className="tabular mt-0.5 text-[11px] text-ink-2">
                  {pct(d.repetidos / d.chamados, 0)} reincidentes · {pct(d.slaViolado / d.chamados, 0)} SLA violado
                  {d.visitaSemResolucao > 0 && <> · {int(d.visitaSemResolucao)} visita(s) sem resolução</>}
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <div className="min-w-0">
          <h3 className="mb-2 text-xs font-medium">Alarmes Zabbix recorrentes (90 dias)</h3>
          <table className="tabular w-full text-xs">
            <thead className="text-ink-2">
              <tr>
                <th className="py-1 text-left font-normal">Alarme</th>
                <th className="py-1 text-right font-normal">Incidentes</th>
                <th className="py-1 text-right font-normal">Clientes</th>
                <th className="py-1 text-right font-normal">Sev. 5</th>
                <th className="py-1 text-right font-normal">Tempo acumulado</th>
              </tr>
            </thead>
            <tbody>
              {zabbix.map((z) => (
                <tr key={z.alarme} className="border-t border-line">
                  <td className="py-1.5">
                    <div>{z.alarme}</div>
                    <div className="mt-1 h-1 rounded-full bg-surface-2">
                      <div className="h-1 rounded-full" style={{ width: `${(100 * z.incidentes) / maxZ}%`, background: "var(--cat-1)" }} />
                    </div>
                  </td>
                  <td className="py-1.5 text-right">{int(z.incidentes)}</td>
                  <td className="py-1.5 text-right">{int(z.clientes)}</td>
                  <td className="py-1.5 text-right">{int(z.sev5)}</td>
                  <td className="py-1.5 text-right">{duracao(z.indispMin)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="min-w-0">
          <h3 className="mb-2 text-xs font-medium">Melhorias internas sugeridas por causa raiz</h3>
          <table className="tabular w-full text-xs">
            <thead className="text-ink-2">
              <tr>
                <th className="py-1 text-left font-normal">Causa raiz</th>
                <th className="py-1 text-right font-normal">Chamados</th>
                <th className="py-1 pl-3 text-left font-normal">Melhoria</th>
              </tr>
            </thead>
            <tbody>
              {porCausa.map((c) => {
                const m = MELHORIA[c.causa];
                return (
                  <tr key={c.causa} className="border-t border-line align-top">
                    <td className="py-1.5">{c.causa}</td>
                    <td className="py-1.5 text-right">
                      {int(c.chamados)}
                      <div className="text-[11px] text-ink-2">{pct(c.repetidos / c.chamados, 0)} reinc.</div>
                    </td>
                    <td className="py-1.5 pl-3">
                      {m ? (
                        <div className="flex items-start gap-2">
                          <DonoTag dono={m.setor} />
                          <span className="text-ink-2">{m.texto}</span>
                        </div>
                      ) : (
                        <span className="text-ink-2">Classificar a causa raiz no fechamento do chamado</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function ordenarPor(ds: DorChamado[], k: (d: DorChamado) => string): string[] {
  const tot = new Map<string, number>();
  for (const d of ds) tot.set(k(d), (tot.get(k(d)) ?? 0) + d.chamados);
  return [...tot.entries()].sort((a, b) => b[1] - a[1]).map(([x]) => x);
}
