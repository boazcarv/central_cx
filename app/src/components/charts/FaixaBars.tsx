"use client";

import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { brl, brlK, FAIXA_COR, FAIXA_ROTULO, int, pct } from "@/lib/format";
import type { Faixa } from "@/lib/types";

export interface FaixaDatum {
  faixa: Faixa;
  clientes: number;
  mrr: number;
}

const tick = { fill: "var(--ink-2)", fontSize: 12 };

/** Barras horizontais por faixa (status). Uma medida por gráfico — clientes OU MRR, nunca eixo duplo. */
export function FaixaBars({ data, medida, total }: { data: FaixaDatum[]; medida: "clientes" | "mrr"; total: number }) {
  const fmt = medida === "mrr" ? brlK : int;
  return (
    <div className="h-[188px] w-full">
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 64, bottom: 0, left: 0 }} barCategoryGap={10}>
          <CartesianGrid horizontal={false} stroke="var(--line)" />
          <XAxis type="number" tick={tick} axisLine={{ stroke: "var(--axis)" }} tickLine={false} tickFormatter={(v: number) => fmt(v)} />
          <YAxis
            type="category"
            dataKey="faixa"
            width={118}
            tick={tick}
            axisLine={false}
            tickLine={false}
            tickFormatter={(f: Faixa) => FAIXA_ROTULO[f]}
          />
          <Tooltip
            cursor={{ fill: "var(--surface-2)" }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const d = payload[0].payload as FaixaDatum;
              return (
                <div className="card px-3 py-2 text-xs shadow-lg">
                  <div className="mb-1 flex items-center gap-1.5 font-medium">
                    <span className="size-2.5 rounded-sm" style={{ background: FAIXA_COR[d.faixa] }} />
                    {FAIXA_ROTULO[d.faixa]}
                  </div>
                  <div className="tabular">
                    {int(d.clientes)} clientes · {brl(d.mrr)}/mês
                  </div>
                  <div className="text-ink-2">
                    {pct(total ? (medida === "mrr" ? d.mrr : d.clientes) / total : 0)} do total filtrado
                  </div>
                </div>
              );
            }}
          />
          <Bar dataKey={medida} barSize={22} radius={[0, 4, 4, 0]} isAnimationActive={false}>
            {data.map((d) => (
              <Cell key={d.faixa} fill={FAIXA_COR[d.faixa]} />
            ))}
            <LabelList dataKey={medida} position="right" formatter={(v: unknown) => fmt(Number(v))} style={{ fill: "var(--ink)", fontSize: 12 }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
