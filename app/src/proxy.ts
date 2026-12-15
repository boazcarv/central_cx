import { NextResponse, type NextRequest } from "next/server";

import { COOKIE_SESSAO, lerToken, podeAcessar, ROTA_INICIAL } from "@/lib/auth";

/**
 * Roteamento por perfil antes de renderizar:
 * - sem sessão → /login (APIs respondem 401);
 * - operacional fora de /operacao → /operacao (APIs respondem 403: expõem métricas do modelo);
 * - /login com sessão → rota inicial do perfil.
 */
export async function proxy(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  const perfil = await lerToken(req.cookies.get(COOKIE_SESSAO)?.value);
  const api = pathname.startsWith("/api/");

  if (pathname === "/login") {
    return perfil ? NextResponse.redirect(new URL(ROTA_INICIAL[perfil], req.url)) : NextResponse.next();
  }

  if (!perfil) {
    if (api) return NextResponse.json({ erro: "sessão necessária" }, { status: 401 });
    const url = new URL("/login", req.url);
    if (pathname !== "/") url.searchParams.set("next", pathname + search);
    return NextResponse.redirect(url);
  }

  if (!podeAcessar(perfil, pathname)) {
    if (api) return NextResponse.json({ erro: "perfil sem acesso" }, { status: 403 });
    return NextResponse.redirect(new URL(ROTA_INICIAL[perfil], req.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico|webp)$).*)"],
};
