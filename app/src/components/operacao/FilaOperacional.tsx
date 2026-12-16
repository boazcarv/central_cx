"use client";

import { LoaderCircle, Radar, Search, X } from "lucide-react";
import { useDeferredValue, useMemo, useState } from "react";

import { ClienteLink } from "@/components/ClienteLink";
import { DonoTag, PerfilChip, PulsoUrgencia } from "@/components/ui";
import type { CxLinha } from "@/lib/adapters/cxAdapter";
import { brl, data, FAIXA_COR, FAIXA_ROTULO } from "@/lib/format";
import { FAIXAS, PERFIS, SETORES, type Faixa } from "@/lib/types";

import { ScoreBloco } from "./ScoreBloco";

const PASSO = 20; // número de linhas a mais a cada clique no botão "Mostrar mais"
const ALERTA: Faixa[] = ["VERMELHO CRÍTICO", "VERMELHO", "AMARELO"];
const sel = "rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink placeholder:text-ink-3 transition-colors hover:bg-surface-hover focus-visible:outline-2 focus-visible:outline-accent";
// Verdes sob demanda: uma requisição por sessão, iniciada já no hover/foco do chip.
let verdesPromise: Promise<CxLinha[]> | null = null;
const carregarVerdes = () =>
  (verdesPromise ??= fetch("/api/operacao/linhas")
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .catch((e) => {
      verdesPromise = null;
      throw e;
    }));

const normaliza = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

/**
 * Fila filtrável (lista do `central_cx`): chips de faixa, busca e filtros aplicados no navegador
 * sobre a lista enxuta do adaptador. Renderiza 20 linhas por vez para cada resposta ficar bem
 * abaixo de 280 ms; a busca usa `useDeferredValue` para a digitação nunca travar.
 */
export function FilaOperacional({ linhas: alerta, porFaixa }: { linhas: CxLinha[]; porFaixa: Record<Faixa, number> }) {
  const [verdes, setVerdes] = useState<CxLinha[] | null>(null);
  const [carregando, setCarregando] = useState(false);
  const linhas = useMemo(() => (verdes ? [...alerta, ...verdes] : alerta), [alerta, verdes]);
  const [faixas, setFaixas] = useState<Set<Faixa>>(() => new Set(ALERTA));
  const [busca, setBusca] = useState("");
  const [perfil, setPerfil] = useState("");
  const [empresa, setEmpresa] = useState("");
  const [segmento, setSegmento] = useState("");
  const [lider, setLider] = useState("");
  const [proativo, setProativo] = useState(false);
  const [limite, setLimite] = useState(PASSO);
  const q = useDeferredValue(busca);

  const vis = useMemo(() => {
    const t = normaliza(q.trim());
    const dig = t.replace(/\D/g, "");
    return linhas.filter(
      (l) =>
        faixas.has(l.faixa) &&
        (!perfil || l.perfil === perfil) &&
        (!empresa || l.empresa === empresa) &&
        (!segmento || l.segmento === segmento) &&
        (!lider || l.setorLider === lider) &&
        (!proativo || l.proativo) &&
        (!t || l.busca.includes(t) || (dig.length >= 4 && l.busca.includes(dig))),
    );
  }, [linhas, faixas, q, perfil, empresa, segmento, lider, proativo]);

  const mudou = <T,>(set: (v: T) => void) => (v: T) => {
    set(v);
    setLimite(PASSO);
  };
  const alternarFaixa = (f: Faixa) => {
    if (f === "VERDE" && !verdes && !faixas.has(f)) {
      setCarregando(true);
      carregarVerdes()
        .then((v) => {
          setVerdes(v);
          mudou(setFaixas)(new Set([...faixas, f]));
        })
        .catch(() => {})
        .finally(() => setCarregando(false));
      return;
    }
    mudou(setFaixas)(
      ((prev) => {
        const n = new Set(prev);
        if (n.has(f)) n.delete(f);
        else n.add(f);
        return n.size ? n : prev;
      })(faixas),
    );
  };

  return (
    <section aria-label="Fila de clientes" className="min-w-0">
      <header className="mb-4">
        <h2 className="text-lg font-semibold tracking-tight">Clientes priorizados</h2>
        <p className="mt-1 text-sm text-ink-2">Busque e filtre os alertas para organizar a triagem da equipe.</p>
      </header>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Faixas">
        {FAIXAS.map((f) => {
          const on = faixas.has(f);
          return (
            <button
              key={f}
              type="button"
              aria-pressed={on}
              onClick={() => alternarFaixa(f)}
              onPointerEnter={f === "VERDE" ? () => void carregarVerdes().catch(() => {}) : undefined}
              onFocus={f === "VERDE" ? () => void carregarVerdes().catch(() => {}) : undefined}
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm transition-colors active:scale-[0.97] ${
                on ? "operacao-chip-active border-transparent" : "border-border bg-surface text-ink-2 hover:text-ink"
              }`}
            >
              {f === "VERDE" && carregando ? (
                <LoaderCircle size={12} className="animate-spin" aria-hidden />
              ) : (
                <span className="size-2 rounded-full" style={{ background: FAIXA_COR[f] }} aria-hidden />
              )}
              {FAIXA_ROTULO[f]} · <span className="tabular">{porFaixa[f]}</span>
            </button>
          );
        })}
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <label className="relative flex min-w-[200px] flex-1 items-center">
          <Search size={15} className="pointer-events-none absolute left-3 text-ink-2" aria-hidden />
          <input
            type="search"
            value={busca}
            onChange={(e) => mudou(setBusca)(e.target.value)}
            placeholder="Buscar cliente, ID ou CNPJ"
            aria-label="Buscar cliente"
            className={`${sel} w-full pl-9`}
          />
        </label>
        <select aria-label="Motivo principal" value={perfil} onChange={(e) => mudou(setPerfil)(e.target.value)} className={sel}>
          <option value="">Todos os motivos</option>
          {PERFIS.map((p) => <option key={p}>{p}</option>)}
        </select>
        <select aria-label="Setor líder" value={lider} onChange={(e) => mudou(setLider)(e.target.value)} className={sel}>
          <option value="">Todos os setores líderes</option>
          {SETORES.map((s) => <option key={s}>{s}</option>)}
        </select>
        <select aria-label="Empresa do grupo" value={empresa} onChange={(e) => mudou(setEmpresa)(e.target.value)} className={sel}>
          <option value="">EVOS e Mesotech</option>
          <option>EVOS</option>
          <option>Mesotech</option>
        </select>
        <select aria-label="Segmento" value={segmento} onChange={(e) => mudou(setSegmento)(e.target.value)} className={sel}>
          <option value="">B2B e B2G</option>
          <option>B2B</option>
          <option>B2G</option>
        </select>
        <button
          type="button"
          aria-pressed={proativo}
          onClick={() => mudou(setProativo)(!proativo)}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm active:scale-[0.97] ${
            proativo ? "operacao-radar-active border-accent text-accent" : "border-border bg-surface text-ink-2 hover:text-ink"
          }`}
        >
          <Radar size={15} aria-hidden /> Radar proativo
        </button>
      </div>

      <p className="mt-3 mb-2 text-sm text-ink-2" aria-live="polite">
        {vis.length} {vis.length === 1 ? "cliente" : "clientes"} · ordenados por faixa e score · toque para abrir a ficha
      </p>

      <ul className="card overflow-hidden">
        {vis.slice(0, limite).map((l) => (
          <li key={l.id} className="border-b border-line last:border-b-0">
            <ClienteLink
              href={`/operacao/clientes/${l.id}`}
              className="grid grid-cols-[52px_minmax(0,1fr)] items-center gap-x-4 gap-y-2 px-4 py-3 hover:bg-surface-2 md:grid-cols-[52px_minmax(0,1.1fr)_minmax(0,1.6fr)_7.5rem]"
            >
              <ScoreBloco score={l.score} faixa={l.faixa} />
              <span className="min-w-0">
                <span className="block truncate font-medium">{l.nome}</span>
                <span className="block text-xs text-ink-3">
                  {l.empresa} · {l.segmento} · {brl(l.valorMensal)}/mês
                </span>
                {(l.proativo || l.cancelamento) && (
                  <span className="mt-1 flex flex-wrap gap-1.5">
                    {l.proativo && (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-surface-2 px-2 py-0.5 text-[11px]">
                        <Radar size={11} aria-hidden /> Atendimento proativo <PulsoUrgencia cor="var(--accent)" />
                      </span>
                    )}
                    {l.cancelamento && <span className="rounded-full bg-surface-2 px-2 py-0.5 text-[11px]">cancelamento em andamento</span>}
                  </span>
                )}
              </span>
              <span className="col-span-2 min-w-0 text-sm md:col-span-1">
                <span className="flex items-center gap-2">
                  <PerfilChip perfil={l.perfil} />
                  {l.ponto && <span className="truncate text-xs text-ink-2">· ponto {l.ponto}</span>}
                </span>
                <span className="mt-0.5 line-clamp-2 leading-snug">{l.motivo}</span>
                {l.proximaAcao && (
                  <span className="mt-0.5 block truncate text-xs text-ink-2">
                    → {l.proximaAcao.acao} ({l.proximaAcao.dono}, até {data(l.proximaAcao.prazo)})
                  </span>
                )}
              </span>
              <span className="col-span-2 flex items-center gap-2 text-xs text-ink-2 md:col-span-1 md:flex-col md:items-end">
                {l.setorLider ? (
                  <>
                    <span className="flex items-center gap-1">
                      <DonoTag dono={l.setorLider} /> líder
                    </span>
                    <span className="whitespace-nowrap">{l.alerta === "preventivo" ? "preventivo · " : ""}triagem 24h</span>
                  </>
                ) : (
                  <span>sem alerta</span>
                )}
              </span>
            </ClienteLink>
          </li>
        ))}
        {vis.length === 0 && (
          <li className="flex items-center gap-2 px-4 py-8 text-sm text-ink-2">
            <X size={15} aria-hidden /> Nenhum cliente com esses filtros.
          </li>
        )}
      </ul>
      {vis.length > limite && (
        <button type="button" onClick={() => setLimite((n) => n + PASSO)} className="mt-3 w-full rounded-lg border border-border bg-surface py-2 text-sm text-ink-2 hover:text-ink active:scale-[0.99]">
          Mostrar mais {Math.min(PASSO, vis.length - limite)} de {vis.length - limite} restantes
        </button>
      )}
    </section>
  );
}
