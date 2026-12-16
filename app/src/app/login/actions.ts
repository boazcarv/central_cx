"use server";

import { redirect } from "next/navigation";

import { CREDENCIAIS_DEMO, podeAcessar, ROTA_INICIAL, type PerfilSessao } from "@/lib/auth";
import { gravarSessao, limparSessao } from "@/lib/session";

export type EstadoLogin = { erro?: string; email?: string };

/** Só redireciona para caminhos internos que o perfil pode abrir (evita open redirect). */
function destino(perfil: PerfilSessao, next: FormDataEntryValue | null): string {
  const n = typeof next === "string" ? next : "";
  if (n.startsWith("/") && !n.startsWith("//") && podeAcessar(perfil, n.split("?")[0])) return n;
  return ROTA_INICIAL[perfil];
}

export async function entrar(_: EstadoLogin, form: FormData): Promise<EstadoLogin> {
  const email = String(form.get("email") ?? "").trim().toLowerCase();
  const senha = String(form.get("senha") ?? "");
  const cred = CREDENCIAIS_DEMO.find((c) => c.email === email && c.senha === senha);
  if (!cred) return { erro: "E-mail ou senha inválidos. Use uma das credenciais de demonstração.", email };
  await gravarSessao(cred.perfil);
  redirect(destino(cred.perfil, form.get("next")));
}

export async function entrarDemo(form: FormData) {
  const perfil = form.get("perfil") === "admin" ? "admin" : "operacional";
  await gravarSessao(perfil);
  redirect(destino(perfil, form.get("next")));
}

export async function sair() {
  await limparSessao();
  redirect("/login");
}
