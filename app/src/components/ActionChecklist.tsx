"use client";

import { CalendarClock, Check } from "lucide-react";
import { useEffect, useState } from "react";

import { data } from "@/lib/format";
import type { Acao } from "@/lib/types";

import { DonoTag } from "./ui";

/** Checklist do playbook. O estado fica só neste navegador (protótipo, sem escrita no Bitrix24). */
export function ActionChecklist({ clienteId, acoes }: { clienteId: number; acoes: Acao[] }) {
  const key = `checklist:${clienteId}`;
  const [feitas, setFeitas] = useState<Record<number, boolean>>({});
  useEffect(() => {
    try {
      setFeitas(JSON.parse(localStorage.getItem(key) ?? "{}"));
    } catch {
      setFeitas({});
    }
  }, [key]);
  const toggle = (i: number) =>
    setFeitas((prev) => {
      const next = { ...prev, [i]: !prev[i] };
      localStorage.setItem(key, JSON.stringify(next));
      return next;
    });
  const n = acoes.filter((_, i) => feitas[i]).length;

  return (
    <div>
      <div className="mb-2 flex items-center justify-between text-xs text-ink-2">
        <span>
          {n} de {acoes.length} concluída(s)
        </span>
        <div className="h-1.5 w-24 overflow-hidden rounded-full bg-surface-2">
          <div
            className="h-full origin-left rounded-full bg-good transition-transform duration-200 ease-out"
            style={{ transform: `scaleX(${acoes.length ? n / acoes.length : 0})` }}
          />
        </div>
      </div>
      <ul className="space-y-1.5">
        {acoes.map((a, i) => (
          <li key={i}>
            <label className="flex cursor-pointer gap-3 rounded-lg p-2 hover:bg-surface-2">
              <input type="checkbox" className="peer sr-only" checked={!!feitas[i]} onChange={() => toggle(i)} />
              <span
                className={`mt-0.5 flex size-4 shrink-0 items-center justify-center rounded border peer-focus-visible:ring-2 peer-focus-visible:ring-accent/50 ${
                  feitas[i] ? "border-good bg-good text-white" : "border-axis border-ink-2/40"
                }`}
                aria-hidden
              >
                {feitas[i] && <Check size={12} strokeWidth={3} />}
              </span>
              <span className="min-w-0 flex-1">
                <span className={`block text-sm ${feitas[i] ? "text-ink-2 line-through" : ""}`}>{a.acao}</span>
                <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-ink-2">
                  <DonoTag dono={a.dono} />
                  <span className="inline-flex items-center gap-1">
                    <CalendarClock size={12} aria-hidden />
                    até {data(a.prazo)} ({a.prazo_dias}d)
                  </span>
                </span>
              </span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}
