"use client";

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { FAIXA_COR, FAIXA_ROTULO, int, PERFIL_COR } from "@/lib/format";
import type { Faixa, Perfil } from "@/lib/types";

const RISCO: Faixa[] = ["VERMELHO CRÍTICO", "VERMELHO", "AMARELO"];
const tick = { fill: "var(--ink-2)", fontSize: 12 };

/** Clientes acima do Verde por perfil, empilhados por faixa (gap de 2px na cor da superfície). */
export function PerfilFaixaStack({ data }: { data: ({ perfil: Perfil } & Record<Faixa, number>)[] }) {
  return (
    <div className="h-[220px] w-full">
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 0 }} barCategoryGap={12}>
          <CartesianGrid horizontal={false} stroke="var(--line)" />
          <XAxis type="number" allowDecimals={false} tick={tick} axisLine={{ stroke: "var(--axis)" }} tickLine={false} />
          <YAxis
            type="category"
            dataKey="perfil"
            width={112}
            axisLine={false}
            tickLine={false}
            tick={({ x, y, payload }: { x: number | string; y: number | string; payload: { value: Perfil } }) => (
              <g transform={`translate(${x},${y})`}>
                <circle cx={-100} cy={0} r={4} fill={PERFIL_COR[payload.value]} />
                <text x={-92} y={4} fontSize={12} fill="var(--ink)">
                  {payload.value}
                </text>
              </g>
            )}
          />
          <Tooltip
            cursor={{ fill: "var(--surface-2)" }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const d = payload[0].payload as { perfil: Perfil } & Record<Faixa, number>;
              return (
                <div className="card px-3 py-2 text-xs shadow-lg">
                  <div className="mb-1 font-medium">{d.perfil}</div>
                  {RISCO.map((f) => (
                    <div key={f} className="tabular flex items-center gap-1.5">
                      <span className="size-2.5 rounded-sm" style={{ background: FAIXA_COR[f] }} />
                      {FAIXA_ROTULO[f]}: {int(d[f])}
                    </div>
                  ))}
                  <div className="mt-1 text-ink-2">Verde (fora do gráfico): {int(d.VERDE)}</div>
                </div>
              );
            }}
          />
          <Legend
            verticalAlign="top"
            align="left"
            iconType="square"
            iconSize={10}
            wrapperStyle={{ fontSize: 12, paddingBottom: 8, color: "var(--ink-2)" }}
            formatter={(v: string) => <span style={{ color: "var(--ink-2)" }}>{FAIXA_ROTULO[v as Faixa]}</span>}
          />
          {RISCO.map((f, i) => (
            <Bar
              key={f}
              dataKey={f}
              stackId="a"
              fill={FAIXA_COR[f]}
              stroke="var(--surface)"
              strokeWidth={2}
              barSize={22}
              radius={i === RISCO.length - 1 ? [0, 4, 4, 0] : 0}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
