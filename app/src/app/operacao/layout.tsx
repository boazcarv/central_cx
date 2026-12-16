import { Activity, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

import { NavOperacao } from "@/components/operacao/NavOperacao";
import { ValidadorPlanilhas } from "@/components/operacao/ValidadorPlanilhas";
import { PerfilSessao } from "@/components/PerfilSessao";
import { getSnapshot } from "@/lib/data";
import { dataHora } from "@/lib/format";
import { exigirPerfil } from "@/lib/session";

/**
 * Visão de execução diária (telas adaptadas do protótipo `central_cx/`): cabeçalho no topo,
 * sem métricas de modelo. O Admin / CEO também pode abrir para ver o que a operação vê.
 */
export default async function OperacaoLayout({ children }: { children: ReactNode }) {
  const perfil = await exigirPerfil("operacional", "admin");
  const { meta } = getSnapshot();
  return (
    <div className="min-h-screen lg:flex">
      <aside className="app-sidebar flex flex-col gap-5 border-b border-white/10 px-4 py-4 lg:sticky lg:top-0 lg:h-screen lg:w-64 lg:shrink-0 lg:justify-between lg:overflow-y-auto lg:border-r lg:border-b-0 lg:px-5 lg:py-6">
        <div className="flex flex-col gap-5 lg:gap-8">
          <div className="flex items-center gap-3">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-accent">
              <Activity size={20} aria-hidden />
            </span>
            <div className="leading-tight">
              <div className="text-sm font-semibold">Central CX</div>
              <div className="text-xs text-ink-3">Experiência do Cliente</div>
            </div>
          </div>
          {/* Importação só para o perfil operacional (a API /api/operacao/planilhas recusa os demais). */}
          <NavOperacao admin={perfil === "admin"} extra={perfil === "operacional" ? <ValidadorPlanilhas /> : null} />
        </div>

        <div className="mt-auto border-t border-white/10 pt-4">
          <div className="sidebar-profile">
            <PerfilSessao perfil={perfil} compacto />
          </div>
          <p className="mt-4 flex items-start gap-2 text-[11px] leading-relaxed text-ink-3">
            <ShieldCheck className="mt-0.5 shrink-0" size={13} aria-hidden />
            Grupo Interjato · dados até {dataHora(meta.data_corte)} (UTC−3) · base fictícia (LGPD); nenhuma mensagem ou tarefa é enviada ao Bitrix24.
          </p>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-9 lg:py-8">{children}</main>
    </div>
  );
}
