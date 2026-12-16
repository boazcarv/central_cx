import { Activity, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";

import { CREDENCIAIS_DEMO } from "@/lib/auth";
import { getSnapshot } from "@/lib/data";
import { dataHora } from "@/lib/format";

import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "Entrar — Central de Experiência do Cliente" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const sp = await searchParams;
  const next = typeof sp.next === "string" ? sp.next : "";
  const { meta } = getSnapshot();
  return (
    <main className="flex min-h-screen items-center justify-center bg-plane px-4 py-10">
      <div className="w-full max-w-[420px]">
        <div className="mb-6 flex items-center gap-2.5">
          <span className="flex size-10 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-sidebar text-accent">
            <Activity size={20} aria-hidden />
          </span>
          <div className="leading-tight">
            <h1 className="text-base font-semibold">Central de Experiência do Cliente</h1>
            <div className="text-xs text-ink-2">Grupo Interjato · antecipação de cancelamentos (90 dias)</div>
          </div>
        </div>
        <section className="card p-6">
          <h2 className="text-lg font-semibold">Entrar</h2>
          <p className="mt-1 text-sm text-ink-2">Cada perfil abre a sua visão: executiva (Admin / CEO) ou de execução diária (Operacional).</p>
          <LoginForm next={next} credenciais={CREDENCIAIS_DEMO} />
        </section>
        <p className="mt-4 flex gap-1.5 text-xs text-ink-3">
          <ShieldCheck size={14} className="mt-0.5 shrink-0" aria-hidden />
          <span>
            Dados fictícios (LGPD), corte em {dataHora(meta.data_corte)}. Sessão de demonstração: nenhuma integração real com Bitrix24, Omie ou Zabbix.
          </span>
        </p>
      </div>
    </main>
  );
}
