import { CircleAlert, CircleCheck, OctagonAlert, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { DONO_COR, FAIXA_COR, FAIXA_ROTULO, PERFIL_COR, scoreTxt } from "@/lib/format";
import type { Faixa, Perfil } from "@/lib/types";

const FAIXA_ICONE = {
  "VERMELHO CRÍTICO": OctagonAlert,
  VERMELHO: TriangleAlert,
  AMARELO: CircleAlert,
  VERDE: CircleCheck,
} as const;

/**
 * Pulso de urgência controlado: `animate-ping` (transform + opacity, GPU) num ponto de 8 px,
 * ciclo lento de 1,6 s e desligado quando o sistema pede menos movimento.
 */
export function PulsoUrgencia({ cor }: { cor: string }) {
  return (
    <span className="relative inline-flex size-2" aria-hidden>
      <span
        className="absolute inline-flex size-full animate-ping rounded-full opacity-60 [animation-duration:1.6s] motion-reduce:animate-none"
        style={{ background: cor }}
      />
      <span className="relative inline-flex size-2 rounded-full" style={{ background: cor }} />
    </span>
  );
}

/** Faixa = status: ícone + rótulo + cor (nunca só cor). Texto na tinta do sistema. */
export function FaixaBadge({ faixa, score, size = "sm", pulse = false }: { faixa: Faixa; score?: number; size?: "sm" | "lg"; pulse?: boolean }) {
  const Icon = FAIXA_ICONE[faixa];
  const cor = FAIXA_COR[faixa];
  const lg = size === "lg";
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full font-medium ${lg ? "px-3 py-1 text-sm" : "px-2 py-0.5 text-xs"}`}
      style={{ background: `color-mix(in oklab, ${cor} 16%, transparent)`, boxShadow: `inset 0 0 0 1px color-mix(in oklab, ${cor} 45%, transparent)` }}
    >
      <Icon size={lg ? 16 : 13} style={{ color: cor }} aria-hidden />
      {score !== undefined && <span className="tabular font-semibold">{scoreTxt(score)}</span>}
      <span>{FAIXA_ROTULO[faixa]}</span>
      {pulse && faixa === "VERMELHO CRÍTICO" && <PulsoUrgencia cor={cor} />}
    </span>
  );
}

export function PerfilChip({ perfil, muted = false }: { perfil: Perfil; muted?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap text-xs ${muted ? "text-ink-2" : ""}`}>
      <span className="size-2.5 rounded-full" style={{ background: PERFIL_COR[perfil] }} aria-hidden />
      {perfil}
    </span>
  );
}

export function DonoTag({ dono }: { dono: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-md bg-surface-2 px-1.5 py-0.5 text-xs font-medium">
      <span className="size-2 rounded-sm" style={{ background: DONO_COR[dono] ?? "var(--ink-2)" }} aria-hidden />
      {dono}
    </span>
  );
}

export function Card({ title, subtitle, action, children, className = "" }: {
  title?: ReactNode;
  subtitle?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`card cv-auto p-5 ${className}`}>
      {(title || action) && (
        <header className="mb-4 flex items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-sm font-semibold">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function StatTile({ label, value, hint, icon }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="card flex flex-col gap-1 p-4">
      <div className="flex items-center gap-1.5 text-xs text-ink-2">
        {icon}
        {label}
      </div>
      <div className="text-2xl font-semibold tracking-tight">{value}</div>
      {hint && <div className="text-xs text-ink-2">{hint}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-ink-2">{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}
