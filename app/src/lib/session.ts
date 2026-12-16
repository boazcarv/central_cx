import "server-only";

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";

import { COOKIE_SESSAO, criarToken, lerToken, type PerfilSessao } from "./auth";

export async function getPerfil(): Promise<PerfilSessao | null> {
  return lerToken((await cookies()).get(COOKIE_SESSAO)?.value);
}

/** Defesa em profundidade: o proxy já redireciona, o layout confere de novo. */
export async function exigirPerfil(...aceitos: PerfilSessao[]): Promise<PerfilSessao> {
  const perfil = await getPerfil();
  if (!perfil) redirect("/login");
  if (!aceitos.includes(perfil)) redirect(perfil === "admin" ? "/admin" : "/operacao");
  return perfil;
}

export async function gravarSessao(perfil: PerfilSessao) {
  const h = await headers();
  (await cookies()).set(COOKIE_SESSAO, await criarToken(perfil), {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    // Cookie de sessão (sem expiração). Secure só atrás de HTTPS, para a demo funcionar em http://localhost e no Docker.
    secure: h.get("x-forwarded-proto") === "https",
  });
}

export async function limparSessao() {
  (await cookies()).delete(COOKIE_SESSAO);
}
