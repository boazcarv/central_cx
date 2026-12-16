"use client";

import { LoaderCircle, LogIn, ShieldCheck, UserRound } from "lucide-react";
import { useActionState } from "react";
import { useFormStatus } from "react-dom";

import { entrar, entrarDemo, type EstadoLogin } from "./actions";

const campo =
  "mt-1 w-full rounded-lg border border-border bg-plane px-3 py-2 text-sm text-ink placeholder:text-ink-3 outline-none focus-visible:ring-2 focus-visible:ring-accent";

function Enviar({ children, className, nome, valor }: { children: React.ReactNode; className: string; nome?: string; valor?: string }) {
  const { pending, data } = useFormStatus();
  // Spinner só no botão clicado (cada atalho tem o próprio <form>).
  const meu = pending && (!nome || data?.get(nome) === valor);
  return (
    <button type="submit" name={nome} value={valor} disabled={pending} className={`${className} active:scale-[0.98] disabled:opacity-70`}>
      {meu ? <LoaderCircle size={16} className="animate-spin" aria-hidden /> : null}
      {children}
    </button>
  );
}

export function LoginForm({ next, credenciais }: { next: string; credenciais: { email: string; senha: string; perfil: string }[] }) {
  const [estado, acao] = useActionState<EstadoLogin, FormData>(entrar, {});
  return (
    <>
      <form action={acao} className="mt-5 space-y-3">
        <input type="hidden" name="next" value={next} />
        <label className="block text-sm">
          E-mail
          <input name="email" type="email" required autoComplete="username" defaultValue={estado.email} className={campo} placeholder="nome@interjato.demo" />
        </label>
        <label className="block text-sm">
          Senha
          <input name="senha" type="password" required autoComplete="current-password" className={campo} />
        </label>
        {estado.erro && (
          <p role="alert" className="rounded-md px-3 py-2 text-sm" style={{ background: "color-mix(in srgb, var(--st-critical) 10%, transparent)", color: "var(--st-critical)" }}>
            {estado.erro}
          </p>
        )}
        <Enviar className="flex w-full items-center justify-center gap-2 rounded-lg bg-accent px-3 py-2.5 text-sm font-medium text-white">
          <LogIn size={16} aria-hidden /> Entrar
        </Enviar>
      </form>

      <div className="my-5 flex items-center gap-3 text-xs text-ink-2">
        <span className="h-px flex-1 bg-line" /> atalhos de demonstração <span className="h-px flex-1 bg-line" />
      </div>

      <div className="grid gap-2">
        <form action={entrarDemo}>
          <input type="hidden" name="next" value={next} />
          <Enviar nome="perfil" valor="admin" className="flex w-full items-center gap-3 rounded-lg border border-border bg-surface px-3 py-2.5 text-left text-sm transition-colors hover:bg-surface-hover">
            <ShieldCheck size={18} style={{ color: "var(--cat-4)" }} aria-hidden />
            <span className="flex-1">
              <span className="block font-medium">Entrar como Admin / CEO</span>
              <span className="block text-xs text-ink-2">Painel executivo, ROI do piloto, saúde do modelo e arquitetura</span>
            </span>
          </Enviar>
        </form>
        <form action={entrarDemo}>
          <input type="hidden" name="next" value={next} />
          <Enviar nome="perfil" valor="operacional" className="flex w-full items-center gap-3 rounded-lg border border-border bg-surface px-3 py-2.5 text-left text-sm transition-colors hover:bg-surface-hover">
            <UserRound size={18} style={{ color: "var(--cat-1)" }} aria-hidden />
            <span className="flex-1">
              <span className="block font-medium">Entrar como Usuário Operacional</span>
              <span className="block text-xs text-ink-2">Fila do dia, ficha do cliente, ações e canais de contato</span>
            </span>
          </Enviar>
        </form>
      </div>

      <details className="mt-4 text-xs text-ink-3">
        <summary className="cursor-pointer">Credenciais do login padrão</summary>
        <ul className="mt-2 space-y-1 font-mono">
          {credenciais.map((c) => (
            <li key={c.email}>
              {c.email} / {c.senha} → {c.perfil}
            </li>
          ))}
        </ul>
      </details>
    </>
  );
}
