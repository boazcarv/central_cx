"use client";

import { ClipboardCheck } from "lucide-react";
import { useEffect, useState } from "react";

type Registro = { quando: string; status: string; obs: string };
const CHAVE = "cx-acoes";
const STATUS = ["Planejada", "Em andamento", "Concluída", "Sem sucesso"];

function ler(): Record<string, Registro[]> {
  try {
    return JSON.parse(localStorage.getItem(CHAVE) ?? "{}");
  } catch {
    return {};
  }
}

/** "Registrar ação" do `central_cx`: fica só neste navegador; na versão real vira tarefa no Bitrix24. */
export function RegistroAcao({ clienteId }: { clienteId: number }) {
  const [regs, setRegs] = useState<Registro[]>([]);
  const [status, setStatus] = useState(STATUS[0]);
  const [obs, setObs] = useState("");
  useEffect(() => setRegs(ler()[clienteId] ?? []), [clienteId]);

  const registrar = (e: React.FormEvent) => {
    e.preventDefault();
    const agora = new Date();
    const p = (n: number) => String(n).padStart(2, "0");
    const reg = { quando: `${p(agora.getDate())}/${p(agora.getMonth() + 1)} ${p(agora.getHours())}:${p(agora.getMinutes())}`, status, obs: obs.trim() };
    const todos = ler();
    const lista = [reg, ...(todos[clienteId] ?? [])];
    todos[clienteId] = lista;
    try {
      localStorage.setItem(CHAVE, JSON.stringify(todos));
    } catch {}
    setRegs(lista);
    setObs("");
  };

  return (
    <form onSubmit={registrar} className="mt-4 grid grid-cols-[minmax(0,1fr)_auto] gap-2 border-t border-line pt-4">
      <select aria-label="Situação da ação" value={status} onChange={(e) => setStatus(e.target.value)} className="rounded-lg border border-border bg-plane px-3 py-2 text-sm text-ink focus-visible:outline-2 focus-visible:outline-accent">
        {STATUS.map((s) => <option key={s}>{s}</option>)}
      </select>
      <button type="submit" className="flex items-center gap-1.5 rounded-lg bg-ink px-3 py-2 text-sm font-medium text-surface active:scale-[0.97]">
        <ClipboardCheck size={15} aria-hidden /> Registrar ação
      </button>
      <textarea
        value={obs}
        onChange={(e) => setObs(e.target.value)}
        placeholder="O que foi feito ou combinado com o cliente"
        aria-label="Observação"
        className="col-span-2 min-h-[64px] rounded-lg border border-border bg-plane p-2.5 text-sm text-ink placeholder:text-ink-3 focus-visible:outline-2 focus-visible:outline-accent"
      />
      <div className="col-span-2 space-y-0.5 text-xs text-ink-2">
        {regs.slice(0, 4).map((r, i) => (
          <div key={i}>
            {r.quando} · <b className="text-ink">{r.status}</b>
            {r.obs ? ` · ${r.obs}` : ""}
          </div>
        ))}
        <div className="pt-1 text-ink-3">No protótipo o registro fica só neste navegador. Na versão integrada, vira tarefa no Bitrix24 (simulado, LGPD).</div>
      </div>
    </form>
  );
}
