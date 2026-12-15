import { Activity, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

import { NavOperacao } from "@/components/operacao/NavOperacao";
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
    <div className="min-h-screen">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3 lg:px-8">
          <div className="flex items-center gap-2">
            <Activity size={20} className="text-accent" aria-hidden />
            <div className="leading-tight">
              <div className="text-sm font-semibold">Central de Experiência</div>
              <div className="text-xs text-ink-2">Operação · triagem 24h</div>
            </div>
          </div>
          <NavOperacao admin={perfil === "admin"} />
          <div className="ml-auto">
            <PerfilSessao perfil={perfil} compacto />
          </div>
        </div>
        <div className="mx-auto flex max-w-[1400px] items-center gap-1.5 px-4 pb-2 text-xs text-ink-2 lg:px-8">
          <ShieldCheck size={13} aria-hidden />
          Grupo Interjato · dados até {dataHora(meta.data_corte)} (UTC−3) · base fictícia (LGPD), nenhuma mensagem ou tarefa é enviada ao Bitrix24
        </div>
      </header>
      <main className="mx-auto max-w-[1400px] px-4 py-6 lg:px-8">{children}</main>
    </div>
  );
}
