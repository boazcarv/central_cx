"use client";

import { startTransition, useEffect, useMemo, useState } from "react";
import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";

import { brl, data, dataHora, duracao, FONTE_COR, int } from "@/lib/format";
import type { EventoTimeline } from "@/lib/types";

type Fonte = EventoTimeline["fonte"];

const LANES: { y: number; fonte: Fonte; tipos: EventoTimeline["tipo"][]; label: string }[] = [
  { y: 6, fonte: "Zabbix", tipos: ["incidente"], label: "Zabbix · incidentes" },
  { y: 5, fonte: "Bitrix24", tipos: ["chamado"], label: "Bitrix24 · chamados abertos" },
  { y: 4, fonte: "Bitrix24", tipos: ["sla_estourado"], label: "Bitrix24 · SLA estourado" },
  { y: 3, fonte: "Bitrix24", tipos: ["cancelamento"], label: "Bitrix24 · cancelamento" },
  { y: 2, fonte: "Omie", tipos: ["vencimento"], label: "Omie · vencimentos" },
  { y: 1, fonte: "Omie", tipos: ["pagamento_atrasado"], label: "Omie · pagos com atraso" },
];
const FONTES: Fonte[] = ["Zabbix", "Bitrix24", "Omie"];

interface Ponto extends EventoTimeline {
  x: number;
  y: number;
  /** "problema" = evento que pesa no risco (falha grave, SLA estourado, título em atraso). */
  problema: boolean;
}

function ehProblema(e: EventoTimeline): boolean {
  switch (e.tipo) {
    case "incidente":
      return (e.sev ?? 0) >= 4 || !!e.aberto;
    case "chamado":
      return !!e.repetido || !!e.visita_sem_resolucao;
    case "vencimento":
      return e.status === "atrasado";
    case "pagamento_atrasado":
      return (e.dias_atraso ?? 0) > 15;
    default:
      return true;
  }
}

/** Marcador: cor = fonte (identidade); forma = tipo; anel crítico = evento-problema. Anel de 2px na cor da superfície. */
function Marca(props: { cx?: number; cy?: number; payload?: Ponto }) {
  const { cx = 0, cy = 0, payload: p } = props;
  if (!p) return null;
  const cor = FONTE_COR[p.fonte];
  const ring = p.problema ? "var(--st-critical)" : "var(--surface)";
  const sw = p.problema ? 2 : 2;
  switch (p.tipo) {
    case "incidente": {
      const r = 3 + (p.sev ?? 2) * 0.9;
      return <circle cx={cx} cy={cy} r={r} fill={p.aberto ? "var(--surface)" : cor} stroke={p.aberto ? cor : ring} strokeWidth={p.aberto ? 3 : sw} opacity={0.9} />;
    }
    case "chamado":
      return p.repetido ? (
        <rect x={cx - 5} y={cy - 5} width={10} height={10} transform={`rotate(45 ${cx} ${cy})`} fill={cor} stroke={ring} strokeWidth={sw} />
      ) : (
        <circle cx={cx} cy={cy} r={5} fill={cor} stroke={ring} strokeWidth={sw} />
      );
    case "sla_estourado":
      return <path d={`M${cx},${cy - 7} L${cx + 7},${cy + 5} L${cx - 7},${cy + 5} Z`} fill={cor} stroke={ring} strokeWidth={sw} />;
    case "cancelamento":
      return <path d={`M${cx - 6},${cy - 6} L${cx + 6},${cy + 6} M${cx + 6},${cy - 6} L${cx - 6},${cy + 6}`} stroke="var(--st-critical)" strokeWidth={3} />;
    case "vencimento": {
      const pago = p.status === "pago_em_dia" || p.status === "a_vencer";
      return (
        <rect
          x={cx - 5}
          y={cy - 5}
          width={10}
          height={10}
          rx={2}
          fill={pago ? "var(--surface)" : cor}
          stroke={p.problema ? "var(--st-critical)" : cor}
          strokeWidth={2}
        />
      );
    }
    case "pagamento_atrasado":
      return <path d={`M${cx},${cy + 7} L${cx + 7},${cy - 5} L${cx - 7},${cy - 5} Z`} fill={cor} stroke={ring} strokeWidth={sw} />;
  }
}

function detalhe(e: EventoTimeline): string {
  switch (e.tipo) {
    case "incidente":
      return `${e.ponto} · sev. ${e.sev} · ${e.aberto ? "ABERTO no corte · " : ""}${duracao(e.dur_min ?? 0)}`;
    case "chamado":
      return `${e.ponto} · prazo ${dataHora(e.prazo)} · ${e.aberto ? "ainda aberto" : `fechado ${dataHora(e.fim)}`}${e.sla_violado ? " · SLA violado" : ""}${e.visita_sem_resolucao ? " · visita sem resolução" : ""}`;
    case "sla_estourado":
      return `${e.ponto} · ${duracao(e.atraso_min ?? 0)} além do prazo`;
    case "vencimento":
      return {
        pago_em_dia: "pago em dia",
        pago_com_atraso: `pago em ${data(e.pagamento)} (${e.dias_atraso}d de atraso)`,
        atrasado: `EM ATRASO há ${e.dias_atraso} dias`,
        a_vencer: "a vencer",
      }[e.status ?? "a_vencer"];
    case "pagamento_atrasado":
      return `${brl(e.valor ?? 0)}`;
    case "cancelamento":
      return `etapa: ${e.etapa}`;
  }
}

const TICK_FMT = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", timeZone: "America/Fortaleza" });

export function Timeline({ eventos, inicio, fim }: { eventos: EventoTimeline[]; inicio: string; fim: string }) {
  const [ativas, setAtivas] = useState<Record<Fonte, boolean>>({ Zabbix: true, Bitrix24: true, Omie: true });
  const [soProblemas, setSoProblemas] = useState(false);
  // O gráfico (Recharts/SVG, a parte mais cara do Raio-X) monta depois do 1º quadro, em transição de baixa
  // prioridade: a rota abre imediatamente e a entrada (opacity/transform na GPU) não espera o SVG.
  const [montado, setMontado] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => startTransition(() => setMontado(true)));
    return () => cancelAnimationFrame(id);
  }, []);
  const x0 = new Date(inicio).getTime();
  const x1 = new Date(fim).getTime();

  // Faixa de cancelamento só aparece quando há pedido; as demais são fixas. y = posição compacta.
  const lanesUsadas = useMemo(() => {
    const usadas = LANES.filter((l) => l.tipos[0] !== "cancelamento" || eventos.some((e) => e.tipo === "cancelamento"));
    return usadas.map((l, i) => ({ ...l, y: usadas.length - i }));
  }, [eventos]);
  const laneDe = (tipo: EventoTimeline["tipo"]) => lanesUsadas.find((l) => l.tipos.includes(tipo))!.y;

  const pontos = useMemo<Ponto[]>(
    () =>
      eventos
        .map((e) => ({ ...e, x: new Date(e.t).getTime(), y: laneDe(e.tipo), problema: ehProblema(e) }))
        // vencimentos antigos ainda em aberto ficam presos na borda esquerda
        .map((p) => (p.x < x0 ? { ...p, x: x0 } : p)),
    [eventos, x0, lanesUsadas],
  );
  const visiveis = pontos.filter((p) => ativas[p.fonte] && (!soProblemas || p.problema));
  const ticks = useMemo(() => {
    const out: number[] = [];
    for (let t = x0; t <= x1; t += 14 * 86400000) out.push(t);
    return out;
  }, [x0, x1]);
  const contagem = (f: Fonte) => pontos.filter((p) => p.fonte === f).length;

  if (eventos.length === 0) {
    return <p className="py-6 text-center text-sm text-ink-2">Nenhum evento Zabbix, Bitrix24 ou Omie nos últimos 90 dias.</p>;
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
        {FONTES.map((f) => (
          <button
            key={f}
            type="button"
            aria-pressed={ativas[f]}
            onClick={() => setAtivas((a) => ({ ...a, [f]: !a[f] }))}
            className={`inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 transition-opacity ${
              ativas[f] ? "border-border bg-surface" : "border-transparent bg-surface-2 opacity-50"
            }`}
          >
            <span className="size-2.5 rounded-full" style={{ background: FONTE_COR[f] }} aria-hidden />
            {f} <span className="tabular text-ink-2">{int(contagem(f))}</span>
          </button>
        ))}
        <label className="ml-2 inline-flex cursor-pointer items-center gap-1.5 text-ink-2">
          <input type="checkbox" checked={soProblemas} onChange={(e) => setSoProblemas(e.target.checked)} className="accent-[var(--accent)]" />
          só eventos que pesam no risco
        </label>
      </div>

      <div className="w-full" style={{ height: 60 + lanesUsadas.length * 44 }}>
        {!montado ? (
          <div className="h-full w-full rounded-lg bg-surface-2/60" aria-hidden />
        ) : (
        <ResponsiveContainer>
          <ScatterChart margin={{ top: 8, right: 16, bottom: 4, left: 8 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis
              type="number"
              dataKey="x"
              domain={[x0, x1]}
              ticks={ticks}
              tickFormatter={(v: number) => TICK_FMT.format(new Date(v))}
              tick={{ fill: "var(--ink-2)", fontSize: 11 }}
              axisLine={{ stroke: "var(--axis)" }}
              tickLine={false}
            />
            <YAxis
              type="number"
              dataKey="y"
              domain={[0.5, lanesUsadas.length + 0.5]}
              ticks={lanesUsadas.map((l) => l.y)}
              tickFormatter={(v: number) => lanesUsadas.find((l) => l.y === v)?.label ?? ""}
              width={170}
              tick={{ fill: "var(--ink-2)", fontSize: 11 }}
              axisLine={false}
              tickLine={false}
            />
            <ReferenceLine
              x={x1}
              stroke="var(--ink-2)"
              strokeDasharray="6 4"
              strokeWidth={1.5}
              label={{ value: "Corte 31/08", position: "insideTopRight", fill: "var(--ink-2)", fontSize: 11 }}
            />
            <Tooltip
              cursor={{ stroke: "var(--axis)" }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const p = payload[0].payload as Ponto;
                return (
                  <div className="card max-w-xs px-3 py-2 text-xs shadow-lg">
                    <div className="mb-0.5 flex items-center gap-1.5 text-ink-2">
                      <span className="size-2.5 rounded-full" style={{ background: FONTE_COR[p.fonte] }} />
                      {p.fonte} · {dataHora(p.t)}
                    </div>
                    <div className="font-medium">{p.titulo}</div>
                    <div className="text-ink-2">{detalhe(p)}</div>
                    {p.problema && <div className="mt-1 font-medium" style={{ color: "var(--st-critical)" }}>▲ pesa no risco</div>}
                  </div>
                );
              }}
            />
            {FONTES.map((f) => (
              <Scatter key={f} name={f} data={visiveis.filter((p) => p.fonte === f)} shape={Marca} isAnimationActive={false} />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
        )}
      </div>

      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-ink-2">
        <Leg><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="var(--cat-1)" /></svg>Incidente (tamanho = severidade)</Leg>
        <Leg><svg width="14" height="14"><circle cx="7" cy="7" r="4.5" fill="var(--surface)" stroke="var(--cat-1)" strokeWidth="3" /></svg>Incidente aberto no corte</Leg>
        <Leg><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="var(--cat-3)" /></svg>Chamado</Leg>
        <Leg><svg width="14" height="14"><rect x="3" y="3" width="8" height="8" transform="rotate(45 7 7)" fill="var(--cat-3)" /></svg>Chamado repetido</Leg>
        <Leg><svg width="14" height="14"><path d="M7,1 L13,12 L1,12 Z" fill="var(--cat-3)" /></svg>SLA estourado</Leg>
        <Leg><svg width="14" height="14"><rect x="2" y="2" width="10" height="10" rx="2" fill="var(--surface)" stroke="var(--cat-2)" strokeWidth="2" /></svg>Vencimento pago em dia</Leg>
        <Leg><svg width="14" height="14"><rect x="2" y="2" width="10" height="10" rx="2" fill="var(--cat-2)" stroke="var(--st-critical)" strokeWidth="2" /></svg>Boleto em atraso</Leg>
        <Leg><svg width="14" height="14"><path d="M7,13 L13,2 L1,2 Z" fill="var(--cat-2)" /></svg>Pagamento com atraso</Leg>
        <Leg><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="var(--cat-1)" stroke="var(--st-critical)" strokeWidth="2" /></svg>Contorno vermelho = pesa no risco</Leg>
      </ul>

      <details className="mt-4">
        <summary className="cursor-pointer text-xs text-ink-2">Ver {int(visiveis.length)} eventos em tabela</summary>
        <div className="mt-2 max-h-80 overflow-auto rounded-lg border border-line">
          <table className="tabular w-full text-xs">
            <thead className="sticky top-0 bg-surface-2 text-left text-ink-2">
              <tr>
                <th className="px-2 py-1.5 font-medium">Data</th>
                <th className="px-2 py-1.5 font-medium">Fonte</th>
                <th className="px-2 py-1.5 font-medium">Evento</th>
                <th className="px-2 py-1.5 font-medium">Detalhe</th>
              </tr>
            </thead>
            <tbody>
              {[...visiveis].reverse().map((p, i) => (
                <tr key={i} className="border-t border-line">
                  <td className="px-2 py-1 whitespace-nowrap">{dataHora(p.t)}</td>
                  <td className="px-2 py-1">{p.fonte}</td>
                  <td className={`px-2 py-1 ${p.problema ? "font-medium" : ""}`}>{p.titulo}</td>
                  <td className="px-2 py-1 text-ink-2">{detalhe(p)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

function Leg({ children }: { children: React.ReactNode }) {
  return <li className="inline-flex items-center gap-1.5">{children}</li>;
}
