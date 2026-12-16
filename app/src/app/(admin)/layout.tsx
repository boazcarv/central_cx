import { Activity, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

import { Nav } from "@/components/Nav";
import { PerfilSessao } from "@/components/PerfilSessao";
import { getSnapshot } from "@/lib/data";
import { dataHora } from "@/lib/format";
import { exigirPerfil } from "@/lib/session";

/** Visão Admin / CEO: painel executivo completo, ROI do piloto, saúde do modelo e arquitetura. */
export default async function AdminLayout({ children }: { children: ReactNode }) {
  const perfil = await exigirPerfil("admin");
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
              <div className="text-sm font-semibold">Central de Experiência</div>
              <div className="text-xs text-ink-3">Grupo Interjato · churn 90d</div>
            </div>
          </div>
          <Nav />
        </div>

        <div className="mt-auto border-t border-white/10 pt-4">
          <div className="sidebar-profile">
            <PerfilSessao perfil={perfil} compacto />
          </div>
          <div className="mt-4 hidden space-y-2 text-[11px] leading-relaxed text-ink-3 lg:block">
            <p>
              <span className="font-medium text-ink-2">Data de corte</span> · {dataHora(meta.data_corte)} (UTC−3)
            </p>
            <p className="flex items-start gap-2">
              <ShieldCheck size={13} className="mt-0.5 shrink-0" aria-hidden />
              Dados fictícios (LGPD). Integrações apenas simuladas.
            </p>
          </div>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-6 lg:px-8">
        <div className="mx-auto max-w-[1344px]">{children}</div>
      </main>
    </div>
  );
}
