"use client";

import { Search, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useState, useTransition } from "react";

type Campo = "empresa" | "segmento" | "perfil" | "faixa" | "q";

const OPCOES: Record<Exclude<Campo, "q">, { label: string; valores: { v: string; l: string }[] }> = {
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

  const aplicar = (patch: Partial<Record<Campo, string | undefined>>) => {
    const next = { ...preservar, ...valores, ...patch } as Record<string, string | undefined>;
    const sp = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) if (v) sp.set(k, v);
    sp.delete("pagina");
    start(() => router.push(`${pathname}${sp.size ? `?${sp}` : ""}`, { scroll: false }));
  };

  const ativos = campos.some((c) => valores[c]);

  return (
    <div className={`flex flex-wrap items-center gap-2 transition-opacity ${pending ? "opacity-60" : ""}`}>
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
      {(campos.filter((c) => c !== "q") as Exclude<Campo, "q">[]).map((campo) => (
        <label key={campo} className="flex items-center">
          <span className="sr-only">{OPCOES[campo].label}</span>
          <select
            value={valores[campo] ?? ""}
            onChange={(e) => aplicar({ [campo]: e.target.value || undefined })}
            className={`h-8 rounded-lg border border-border bg-surface px-2 text-sm outline-none focus:ring-2 focus:ring-accent/40 ${
              valores[campo] ? "font-medium text-ink" : "text-ink-2"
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
