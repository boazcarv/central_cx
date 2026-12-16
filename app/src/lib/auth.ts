/**
 * Sessão de demonstração por perfil. Usada pelo proxy (antes de renderizar) e pelas
 * server actions de login. Sem dependências de Node: só Web Crypto, disponível nos dois.
 *
 * O cookie guarda `perfil.assinatura` (HMAC-SHA256). Não é um sistema de identidade:
 * protege contra trocar o perfil editando o cookie, não substitui SSO na produção.
 */
export type PerfilSessao = "admin" | "operacional";

export const COOKIE_SESSAO = "cx_sessao";

export const PERFIL_ROTULO: Record<PerfilSessao, string> = {
  admin: "Admin / CEO",
  operacional: "Usuário Operacional",
};

export const ROTA_INICIAL: Record<PerfilSessao, string> = {
  admin: "/admin",
  operacional: "/operacao",
};

/** Credenciais fictícias do login padrão (protótipo, dados LGPD-safe). */
export const CREDENCIAIS_DEMO: { email: string; senha: string; perfil: PerfilSessao }[] = [
  { email: "ceo@interjato.demo", senha: "interjato", perfil: "admin" },
  { email: "operacao@interjato.demo", senha: "interjato", perfil: "operacional" },
];

const SEGREDO = process.env.CX_SESSION_SECRET ?? "cx-demo-somente-prototipo-troque-em-producao";

let chave: Promise<CryptoKey> | null = null;
function getChave() {
  chave ??= crypto.subtle.importKey("raw", new TextEncoder().encode(SEGREDO), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return chave;
}

async function assinar(valor: string): Promise<string> {
  const sig = await crypto.subtle.sign("HMAC", await getChave(), new TextEncoder().encode(valor));
  return btoa(String.fromCharCode(...new Uint8Array(sig))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export async function criarToken(perfil: PerfilSessao): Promise<string> {
  return `${perfil}.${await assinar(perfil)}`;
}

export async function lerToken(token: string | undefined | null): Promise<PerfilSessao | null> {
  if (!token) return null;
  const [perfil, sig] = token.split(".");
  if (perfil !== "admin" && perfil !== "operacional") return null;
  const esperado = await assinar(perfil);
  // Comparação em tempo constante.
  if (!sig || sig.length !== esperado.length) return null;
  let dif = 0;
  for (let i = 0; i < sig.length; i++) dif |= sig.charCodeAt(i) ^ esperado.charCodeAt(i);
  return dif === 0 ? perfil : null;
}

/** O operacional só enxerga a visão de execução; o admin enxerga tudo. */
export function podeAcessar(perfil: PerfilSessao, pathname: string): boolean {
  if (perfil === "admin") return true;
  return pathname === "/operacao" || pathname.startsWith("/operacao/") || pathname.startsWith("/api/operacao/");
}
