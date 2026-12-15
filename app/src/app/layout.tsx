import { Activity, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import type { ReactNode } from "react";

import { MotionProviders } from "@/components/motion/Providers";
import { Nav } from "@/components/Nav";
import { getSnapshot } from "@/lib/data";
import { dataHora } from "@/lib/format";

import "./globals.css";

export const metadata: Metadata = {
  title: "Central de Experiência do Cliente — Grupo Interjato",
  description: "Antecipação de pedidos de cancelamento cruzando Zabbix, Bitrix24 e Omie",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  const { meta } = getSnapshot();
  return (
    <html lang="pt-BR">
      <body className="min-h-screen font-sans antialiased">
        <MotionProviders>
        <div className="mx-auto flex min-h-screen max-w-[1600px] flex-col lg:flex-row">
          <aside className="border-b border-border bg-surface px-4 py-4 lg:sticky lg:top-0 lg:h-screen lg:w-64 lg:shrink-0 lg:border-r lg:border-b-0">
            <div className="mb-5 flex items-center gap-2 px-2">
              <Activity size={20} className="text-accent" aria-hidden />
              <div className="leading-tight">
                <div className="text-sm font-semibold">Central de Experiência</div>
                <div className="text-xs text-ink-2">Grupo Interjato · churn 90d</div>
              </div>
            </div>
            <Nav />
            <div className="mt-6 hidden space-y-2 rounded-lg bg-surface-2 p-3 text-xs text-ink-2 lg:block">
              <div>
                <span className="font-medium text-ink">Data de corte</span>
                <br />
                {dataHora(meta.data_corte)} (UTC−3)
              </div>
              <div className="flex gap-1.5">
                <ShieldCheck size={14} className="mt-0.5 shrink-0" aria-hidden />
                <span>Dados fictícios (LGPD). Integrações apenas simuladas.</span>
              </div>
            </div>
          </aside>
          <main className="min-w-0 flex-1 px-4 py-6 lg:px-8">{children}</main>
        </div>
        </MotionProviders>
      </body>
    </html>
  );
}
