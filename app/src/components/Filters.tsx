"use client";

import { LayoutGroup, motion } from "framer-motion";
import { LoaderCircle, Radar, Search, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useOptimistic, useState, useTransition } from "react";

import { marcarInteracao } from "./motion/orcamento";
import { TRANSICAO } from "./motion/tokens";

type Campo = "empresa" | "segmento" | "perfil" | "faixa" | "lider" | "proativo" | "q";

const OPCOES: Record<Exclude<Campo, "q" | "proativo">, { label: string; valores: { v: string; l: string }[] }> = {
  empresa: {
    label: "Empresa",
    valores: [
      { v: "EVOS", l: "EVOS (Interjato)" },
      { v: "Mesotech", l: "Mesotech" },
    ],
  },
  segmento: { label: "Segmento", valores: [{ v: "B2B", l: "B2B" }, { v: "B2G", l: "B2G" }] },
  perfil: {
    label: "Perfil",
    valores: ["Técnico", "Financeiro", "Relacionamento", "Misto"].map((v) => ({ v, l: v })),
  },
  faixa: {
    label: "Faixa",
    valores: [
      { v: "VERMELHO CRÍTICO", l: "Vermelho Crítico" },
      { v: "VERMELHO", l: "Vermelho" },
      { v: "AMARELO", l: "Amarelo" },
      { v: "VERDE", l: "Verde" },
    ],
  },
  lider: {
    label: "Setor líder",
    valores: ["NOC", "Comercial", "Projetos", "Financeiro"].map((v) => ({ v, l: v })),
  },
};

/**
 * Filtros em uma linha acima dos gráficos/tabela. Atualiza apenas a URL:
 * o recorte é feito no servidor (Server Components), nada de JSON grande no navegador.
 */
export function Filters({
  campos,
  valores,
  preservar = {},
}: {
  campos: Campo[];
  valores: Partial<Record<Campo, string>>;
  preservar?: Record<string, string>;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, start] = useTransition();
  const [q, setQ] = useState(valores.q ?? "");
  // Estado otimista: o controle reflete o clique no mesmo quadro; o servidor recorta os dados em seguida.
  const [vis, setVis] = useOptimistic(valores, (atual, patch: Partial<Record<Campo, string | undefined>>) => ({ ...atual, ...patch }));

  const urlPara = (patch: Partial<Record<Campo, string | undefined>>) => {
    const next = { ...preservar, ...valores, ...patch } as Record<string, string | undefined>;
    const sp = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) if (v) sp.set(k, v);
    sp.delete("pagina");
    return `${pathname}${sp.size ? `?${sp}` : ""}`;
  };
  const aplicar = (patch: Partial<Record<Campo, string | undefined>>) => {
    const url = urlPara(patch);
    marcarInteracao();
    start(() => {
      setVis(patch);
      router.push(url, { scroll: false });
    });
  };
  // Pré-carrega (RSC completo) os recortes prováveis: o clique encontra os dados no cache.
  const prefetch = (patches: Partial<Record<Campo, string | undefined>>[]) => {
    for (const p of patches) router.prefetch(urlPara(p), { kind: "full" });
  };
  const chave = JSON.stringify(valores);
  useEffect(() => {
    if (!campos.includes("empresa")) return;
    const id = setTimeout(() => prefetch([{ empresa: undefined }, { empresa: "EVOS" }, { empresa: "Mesotech" }]), 300);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chave, pathname]);

  const ativos = campos.some((c) => vis[c]);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span
        className={`inline-flex size-4 items-center justify-center text-ink-2 transition-opacity duration-150 ${pending ? "opacity-100" : "opacity-0"}`}
        role="status"
        aria-label={pending ? "Atualizando" : undefined}
      >
        <LoaderCircle size={14} className="animate-spin motion-reduce:animate-none" aria-hidden />
      </span>
      {campos.includes("empresa") && (
        <LayoutGroup id="filtro-empresa">
          <div role="radiogroup" aria-label="Empresa" className="inline-flex h-8 items-center rounded-lg border border-border bg-surface p-0.5 text-sm">
            {[
              { v: undefined, l: "Todas" },
              { v: "EVOS", l: "EVOS" },
              { v: "Mesotech", l: "Mesotech" },
            ].map((o) => {
              const ativo = (vis.empresa ?? undefined) === o.v;
              return (
                <button
                  key={o.l}
                  type="button"
                  role="radio"
                  aria-checked={ativo}
                  title={o.v === "EVOS" ? "EVOS (Interjato Serviços - IS)" : undefined}
                  onClick={() => !ativo && aplicar({ empresa: o.v })}
                  className={`relative h-full rounded-md px-2.5 ${ativo ? "font-medium text-ink" : "text-ink-2 hover:text-ink"}`}
                >
                  {ativo && <motion.span layoutId="empresa-ativa" transition={TRANSICAO} className="absolute inset-0 rounded-md bg-surface-2 shadow-sm" aria-hidden />}
                  <span className="relative">{o.l}</span>
                </button>
              );
            })}
          </div>
        </LayoutGroup>
      )}
      {campos.includes("q") && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            aplicar({ q: q || undefined });
          }}
          className="relative"
        >
          <Search size={14} className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-ink-2" aria-hidden />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Cliente, ID ou CNPJ"
            aria-label="Buscar cliente"
            className="h-8 w-52 rounded-lg border border-border bg-surface pr-2 pl-8 text-sm outline-none focus:ring-2 focus:ring-accent/40"
          />
        </form>
      )}
      {(campos.filter((c) => c !== "q" && c !== "proativo" && c !== "empresa") as Exclude<Campo, "q" | "proativo">[]).map((campo) => (
        <label key={campo} className="flex items-center">
          <span className="sr-only">{OPCOES[campo].label}</span>
          <select
            onPointerEnter={() => prefetch([{ [campo]: undefined }, ...OPCOES[campo].valores.map((o) => ({ [campo]: o.v }))])}
            onFocus={() => prefetch([{ [campo]: undefined }, ...OPCOES[campo].valores.map((o) => ({ [campo]: o.v }))])}
            value={vis[campo] ?? ""}
            onChange={(e) => aplicar({ [campo]: e.target.value || undefined })}
            className={`h-8 rounded-lg border border-border bg-surface px-2 text-sm outline-none focus:ring-2 focus:ring-accent/40 ${
              vis[campo] ? "font-medium text-ink" : "text-ink-2"
            }`}
          >
            <option value="">{OPCOES[campo].label}: todos</option>
            {OPCOES[campo].valores.map((o) => (
              <option key={o.v} value={o.v}>
                {OPCOES[campo].label}: {o.l}
              </option>
            ))}
          </select>
        </label>
      ))}
      {campos.includes("proativo") && (
        <button
          type="button"
          aria-pressed={vis.proativo === "1"}
          onPointerEnter={() => prefetch([{ proativo: vis.proativo === "1" ? undefined : "1" }])}
          onFocus={() => prefetch([{ proativo: vis.proativo === "1" ? undefined : "1" }])}
          onClick={() => aplicar({ proativo: vis.proativo === "1" ? undefined : "1" })}
          className={`inline-flex h-8 items-center gap-1.5 rounded-lg border px-2 text-sm transition-transform duration-150 active:scale-[0.97] ${
            vis.proativo === "1" ? "border-accent bg-accent/10 font-medium text-ink" : "border-border bg-surface text-ink-2 hover:text-ink"
          }`}
        >
          <Radar size={14} aria-hidden /> Atendimento proativo
        </button>
      )}
      {ativos && (
        <button
          type="button"
          onClick={() => {
            setQ("");
            aplicar(Object.fromEntries(campos.map((c) => [c, undefined])));
          }}
          className="inline-flex h-8 items-center gap-1 rounded-lg px-2 text-sm text-ink-2 hover:bg-surface-2 hover:text-ink"
        >
          <X size={14} aria-hidden /> Limpar
        </button>
      )}
    </div>
  );
}
