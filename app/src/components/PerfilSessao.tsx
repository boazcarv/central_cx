import { LogOut, ShieldCheck, UserRound } from "lucide-react";

import { sair } from "@/app/login/actions";
import { PERFIL_ROTULO, type PerfilSessao as Perfil } from "@/lib/auth";

/** Indicador do perfil logado + "Sair / Trocar perfil" (server action, sem JS no cliente). */
export function PerfilSessao({ perfil, compacto = false }: { perfil: Perfil; compacto?: boolean }) {
  const Icone = perfil === "admin" ? ShieldCheck : UserRound;
  return (
    <div className={`flex items-center gap-2 ${compacto ? "" : "rounded-lg border border-border bg-surface p-2.5"}`}>
      <span
        className="flex size-8 shrink-0 items-center justify-center rounded-full bg-surface-2"
        style={{ color: perfil === "admin" ? "var(--cat-4)" : "var(--cat-1)" }}
        aria-hidden
      >
        <Icone size={16} />
      </span>
      <div className="min-w-0 flex-1 leading-tight">
        <div className="text-[11px] text-ink-2">Perfil logado</div>
        <div className="truncate text-sm font-medium">{PERFIL_ROTULO[perfil]}</div>
      </div>
      <form action={sair}>
        <button
          type="submit"
          className="flex items-center gap-1.5 whitespace-nowrap rounded-md border border-border px-2.5 py-1.5 text-xs text-ink-2 hover:bg-surface-2 hover:text-ink active:scale-[0.97]"
          title="Encerrar a sessão e escolher outro perfil"
        >
          <LogOut size={13} aria-hidden />
          Sair / Trocar perfil
        </button>
      </form>
    </div>
  );
}
