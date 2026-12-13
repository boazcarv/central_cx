"""Gera a base fictícia no formato de exportação de cada sistema (Bitrix24, Omie, Zabbix).

Nenhum dado real é usado (LGPD): nomes, IDs e valores são inventados.

Como a simulação funciona, em linguagem simples:
- Cada cliente tem "episódios" escondidos de três tipos: problema técnico, atrito no
  atendimento e aperto financeiro. Um episódio dura alguns meses.
- Os episódios deixam rastros nos sistemas: mais quedas no Zabbix, chamados repetidos e
  reabertos no Bitrix24, atrasos e faturas em aberto no Omie.
- A chance de o cliente pedir cancelamento sobe durante os episódios e perto da
  renovação do contrato. O motivo declarado segue o episódio que mais pesou.
- A simulação vai além da data de corte: os cancelamentos depois do corte ficam
  fora da base e são salvos num "gabarito" para validação cega.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

INICIO_BASE = pd.Timestamp("2025-01-01")
CORTE = pd.Timestamp("2026-12-01")  # "hoje": a base só tem eventos antes desta data
FIM_SIMULACAO = pd.Timestamp("2027-02-01")
HORIZONTE_GABARITO_DIAS = 60

EMPRESAS = {
    "EVOS": dict(peso=0.45, publico=0.40, pontos=(1, 25), preco=(380, 900),
                 tipos=["Link dedicado", "SD-WAN"], segmento="Conectividade", taxa=0.30),
    "Mesotech": dict(peso=0.25, publico=0.50, pontos=(2, 40), preco=(220, 520),
                     tipos=["Câmera/NVR", "Controle de acesso"], segmento="Videomonitoramento", taxa=0.35),
    "Zaori Data": dict(peso=0.15, publico=0.30, pontos=(1, 3), preco=(900, 2400),
                       tipos=["Plataforma"], segmento="Dados e monitoramento", taxa=0.18),
    "Gotiva": dict(peso=0.10, publico=1.00, pontos=(1, 2), preco=(1500, 4200),
                   tipos=["Plataforma"], segmento="IA para setor público", taxa=0.15),
    "Instituto Affare": dict(peso=0.05, publico=0.40, pontos=(1, 2), preco=(700, 1800),
                             tipos=["Plataforma"], segmento="Pesquisas", taxa=0.15),
}

CIDADES = ["Natal", "Parnamirim", "Mossoró", "Caicó", "São Gonçalo do Amarante", "Macaíba",
           "Ceará-Mirim", "Currais Novos", "Pau dos Ferros", "Assú", "Santa Cruz", "João Câmara"]

# Nomes 100% inventados, para não sugerir clientes reais.
_PREFIXOS = ["Brisa", "Duna", "Coral", "Maré", "Sol", "Vento", "Salina", "Cajueiro", "Farol", "Recife",
             "Jangada", "Potengi", "Areia", "Serra", "Lagoa", "Cardeiro", "Mandacaru", "Oiticica"]
_SUFIXOS = ["Tec", "Log", "Med", "Agro", "Net", "Mar", "Sul", "Norte", "Prime", "Vida", "Max", "Lab"]
_RAMOS = ["Comércio", "Logística", "Saúde", "Indústria", "Educação", "Varejo", "Energia", "Engenharia"]
_ORGAOS = ["Prefeitura Municipal de {c}", "Secretaria de Educação de {c}", "Câmara Municipal de {c}",
           "Secretaria de Saúde de {c}", "Autarquia de Trânsito de {c}", "Instituto de Previdência de {c}"]
_ORGAOS_JUSTICA = ["Tribunal Regional Fictício {n}", "Procuradoria Fictícia {n}", "Defensoria Fictícia {n}",
                   "Ministério Público Fictício {n}"]
_CIDADES_FICTICIAS = ["Vila Serena", "Pedra Clara", "Riacho Verde", "Monte Alvo", "Lagoa Funda",
                      "Barra Nova", "Serra do Vento", "Campo Alegre do Norte", "Porto Calmo", "Santa Aurora",
                      "Alto da Brisa", "Várzea Bonita", "Boa Ventura", "Cruzeta Nova", "Sítio Novo do Leste",
                      "Lajedo Manso", "Baixio Grande", "Poço Doce", "Areal do Oeste", "Boqueirão Azul"]

MOTIVOS = {
    "tec": ["Instabilidade recorrente do serviço", "Quedas frequentes", "Qualidade abaixo do contratado"],
    "fric": ["Insatisfação com o atendimento", "Demora na resolução de chamados"],
    "fin": ["Dificuldade financeira", "Corte de custos / inadimplência"],
    "ren": ["Proposta de concorrente", "Preço na renovação"],
    "base": ["Encerramento das atividades", "Mudança de endereço", "Fim do contrato / nova licitação",
             "Corte de orçamento"],
}

SEV_MEDIA, SEV_ALTA, SEV_DESASTRE = 3, 4, 5


@dataclass
class Episodio:
    inicio: int  # índice do mês
    fim: int
    intensidade: float
    pontos_afetados: frozenset = field(default_factory=frozenset)


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + np.exp(-x))


def _iso(ts: pd.Timestamp) -> str:
    """Formato de data/hora que o Bitrix24 devolve na API (horário de Brasília)."""
    return ts.strftime("%Y-%m-%dT%H:%M:%S-03:00")


def _br(ts) -> str:
    """Formato dd/mm/aaaa usado pelo Omie."""
    return "" if ts is None or pd.isna(ts) else pd.Timestamp(ts).strftime("%d/%m/%Y")


def _unix(ts: pd.Timestamp) -> int:
    return int((ts - pd.Timestamp("1970-01-01")).total_seconds()) + 3 * 3600  # BRT -> UTC


def simular(n_clientes: int = 600, seed: int = 42) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    meses = pd.date_range(INICIO_BASE, FIM_SIMULACAO - pd.Timedelta(days=1), freq="MS")
    n_meses = len(meses)

    empresas_nomes = list(EMPRESAS)
    pesos = np.array([EMPRESAS[e]["peso"] for e in empresas_nomes])

    clientes, pontos, quedas, chamados, faturas, cancelamentos, gabarito = [], [], [], [], [], [], []
    nomes_usados: set[str] = set()
    hostid, eventid, chamado_id, fatura_id, deal_id = 10500, 880000, 52000, 300000, 7000

    for i in range(n_clientes):
        cid = 1001 + i
        emp = empresas_nomes[rng.choice(len(empresas_nomes), p=pesos)]
        cfg = EMPRESAS[emp]
        publico = rng.random() < cfg["publico"]
        cidade = CIDADES[rng.integers(len(CIDADES))] if not publico else None

        # Nome fictício único (depois de algumas colisões, numera)
        for tentativa in range(200):
            if publico:
                if emp == "Gotiva" or rng.random() < 0.15:
                    nome = rng.choice(_ORGAOS_JUSTICA).format(n=rng.integers(1, 30))
                else:
                    nome = rng.choice(_ORGAOS).format(c=rng.choice(_CIDADES_FICTICIAS))
            else:
                nome = f"{rng.choice(_PREFIXOS)}{rng.choice(_SUFIXOS)} {rng.choice(_RAMOS)} Ltda"
            if tentativa > 20:
                nome = f"{nome} {tentativa}"
            if nome not in nomes_usados:
                nomes_usados.add(nome)
                break
        if cidade is None:
            cidade = CIDADES[rng.integers(len(CIDADES))]

        # Início do contrato: 70% já eram clientes antes da base
        if rng.random() < 0.70:
            inicio = pd.Timestamp("2019-01-01") + pd.Timedelta(days=int(rng.integers(0, 6 * 365)))
        else:
            inicio = INICIO_BASE + pd.Timedelta(days=int(rng.integers(0, 640)))
        inicio = inicio.normalize()
        prazo = int(rng.choice([12, 24, 36], p=[0.5, 0.35, 0.15]))

        lo, hi = cfg["pontos"]
        n_pontos = int(np.clip(np.round(np.exp(rng.normal(np.log(max(lo, 1) + 2), 0.7))), lo, hi))
        preco_ponto = rng.uniform(*cfg["preco"])
        mensalidade = round(preco_ponto * n_pontos ** 0.85 * rng.uniform(0.9, 1.1), 2)

        clientes.append(dict(id=cid, nome=nome, empresa=emp, segmento=cfg["segmento"],
                             publico=publico, cidade=cidade, inicio=inicio, prazo=prazo,
                             mensalidade=mensalidade))

        # Pontos (hosts no Zabbix)
        hosts = []
        for p in range(n_pontos):
            hostid += 1
            tipo = cfg["tipos"][rng.integers(len(cfg["tipos"]))]
            if publico and emp == "Mesotech":
                pnome = f"Escola Municipal {p + 1:02d}" if rng.random() < 0.5 else f"Unidade {p + 1:02d}"
            else:
                pnome = "Sede" if p == 0 else f"Unidade {p + 1:02d}"
            host = f"{emp.split()[0].lower()}-c{cid}-p{p + 1:02d}"
            hosts.append(dict(hostid=hostid, host=host, name=f"{nome} - {pnome}", tipo=tipo))
            pontos.append(dict(hostid=hostid, host=host, name=f"{pnome}", tag_cliente=str(cid),
                               tag_tipo=tipo, tag_empresa=emp))

        # Propensões do cliente (estáveis)
        prop_tec = float(np.exp(rng.normal(0, 0.45)))
        sens_tec = rng.uniform(0.6, 1.4)
        p_ep = dict(tec=0.022, fric=0.015, fin=0.009 if publico else 0.017)

        # Episódios escondidos
        episodios: dict[str, list[Episodio]] = {k: [] for k in p_ep}
        for k, p in p_ep.items():
            m = 0
            while m < n_meses:
                if rng.random() < p:
                    dur = int(min(1 + rng.geometric(0.4), 7))
                    afet = frozenset(rng.choice(n_pontos, size=max(1, int(np.ceil(n_pontos * rng.uniform(0.3, 1.0)))),
                                                replace=False).tolist())
                    episodios[k].append(Episodio(m, m + dur, rng.uniform(0.5, 1.0), afet))
                    m += dur + int(rng.integers(2, 6))
                else:
                    m += 1

        def intensidade(k: str, m: int) -> tuple[float, frozenset]:
            # Problemas escalam: o primeiro mês do episódio é mais leve
            for ep in episodios[k]:
                if ep.inicio <= m < ep.fim:
                    rampa = 0.55 if m == ep.inicio else 1.0
                    return ep.intensidade * rampa, ep.pontos_afetados
            return 0.0, frozenset()

        cancelado_em: pd.Timestamp | None = None
        historico_chamados: list[tuple[pd.Timestamp, str, int | None]] = []

        for m, mes in enumerate(meses):
            fim_mes = mes + pd.offsets.MonthBegin(1)
            if fim_mes <= inicio:
                continue
            if cancelado_em is not None:
                break
            ativo_desde = max(mes, inicio)
            dias_mes = (fim_mes - ativo_desde).days

            it, afet = intensidade("tec", m)
            ifr, _ = intensidade("fric", m)
            ifi, _ = intensidade("fin", m)

            # --- Quedas e instabilidades (Zabbix) ---
            for pi, h in enumerate(hosts):
                base = cfg["taxa"] * prop_tec
                lam = base * (1 + 7 * it * (pi in afet)) * dias_mes / 30
                for _ in range(rng.poisson(lam)):
                    t0 = ativo_desde + pd.Timedelta(minutes=int(rng.integers(0, dias_mes * 1440)))
                    instab = rng.random() < 0.55
                    if instab:
                        dur = float(np.exp(rng.normal(2.6, 0.8)))
                        sev = SEV_ALTA if rng.random() < 0.3 else SEV_MEDIA
                        nome_tr = rng.choice(["Perda de pacotes acima de 10%", "Latência alta", "Uso de CPU alto"])
                    else:
                        dur = float(np.exp(rng.normal(3.2, 1.0))) * (1 + 2 * it * (pi in afet))
                        sev = SEV_DESASTRE if dur > 120 else SEV_ALTA
                        nome_tr = {"Câmera/NVR": "Câmera offline", "Controle de acesso": "Controladora offline",
                                   "Plataforma": "Serviço indisponível"}.get(h["tipo"], "Link down")
                    dur = min(dur, 2880.0)
                    t1 = t0 + pd.Timedelta(minutes=dur)
                    eventid += 1
                    quedas.append(dict(eventid=eventid, hostid=h["hostid"], name=f"{nome_tr} em {h['host']}",
                                       severity=sev, inicio=t0, fim=t1))
                    # Queda pode virar chamado
                    p_ch = (0.08 if instab else 0.15 + 0.25 * (dur > 30)) + 0.2 * ifr
                    if rng.random() < p_ch:
                        cat = "Lentidão" if instab else {"Câmera/NVR": "Câmera offline",
                                                         "Controle de acesso": "Controle de acesso",
                                                         "Plataforma": "Plataforma indisponível"}.get(h["tipo"], "Sem conexão")
                        historico_chamados.append((t0 + pd.Timedelta(minutes=int(rng.integers(5, 90))), cat, pi))

            # --- Chamados de rotina e de atrito/financeiro ---
            n_rot = rng.poisson((0.35 + 0.08 * np.sqrt(n_pontos)) * dias_mes / 30)
            cats_rot = ["Dúvida de uso", "Faturamento", "Instalação/mudança", "Lentidão", "Outros"]
            for _ in range(n_rot):
                t0 = ativo_desde + pd.Timedelta(minutes=int(rng.integers(0, dias_mes * 1440)))
                historico_chamados.append((t0, rng.choice(cats_rot, p=[0.35, 0.2, 0.15, 0.15, 0.15]), None))
            for _ in range(rng.poisson(1.2 * ifr * dias_mes / 30)):  # reclamações durante o atrito
                t0 = ativo_desde + pd.Timedelta(minutes=int(rng.integers(0, dias_mes * 1440)))
                historico_chamados.append((t0, rng.choice(["Reclamação", "Lentidão", "Outros"]), None))
            for _ in range(rng.poisson(0.9 * ifi * dias_mes / 30)):
                t0 = ativo_desde + pd.Timedelta(minutes=int(rng.integers(0, dias_mes * 1440)))
                historico_chamados.append((t0, "Faturamento", None))

            # Chamados deste mês (com repetições durante atrito)
            do_mes = [c for c in historico_chamados if ativo_desde <= c[0] < fim_mes]
            repetidos = []
            for (t0, cat, pi) in do_mes:
                if rng.random() < 0.15 + 0.6 * ifr:
                    repetidos.append((t0 + pd.Timedelta(days=float(rng.uniform(2, 12))), cat, pi))
            for (t0, cat, pi) in sorted(do_mes + repetidos, key=lambda c: c[0]):
                chamado_id += 1
                horas = float(np.exp(rng.normal(np.log(6), 0.9))) * (1 + 4 * ifr)
                reaberto = rng.random() < 0.06 + 0.35 * ifr
                if reaberto:
                    horas *= 1.8
                csat = None
                if rng.random() < 0.4:
                    csat = int(np.clip(np.round(rng.normal(4.4 - 2.0 * ifr - 0.9 * it, 0.7)), 1, 5))
                prio = "Alta" if cat in ("Sem conexão", "Câmera offline", "Plataforma indisponível") else \
                    rng.choice(["Média", "Baixa"], p=[0.6, 0.4])
                chamados.append(dict(id=chamado_id, cid=cid, cat=cat, prio=prio,
                                     canal=rng.choice(["Telefone", "WhatsApp", "E-mail", "Portal"],
                                                      p=[0.35, 0.4, 0.15, 0.1]),
                                     host=hosts[pi]["host"] if pi is not None else "",
                                     aberto=t0, fechado=t0 + pd.Timedelta(hours=horas), reaberto=reaberto, csat=csat))
            historico_chamados = [c for c in historico_chamados if c[0] >= fim_mes]

            # --- Fatura do mês (Omie) ---
            if mes >= inicio.replace(day=1):
                fatura_id += 1
                venc = mes + pd.Timedelta(days=19 if publico else 9)
                if publico:
                    atraso = max(0.0, rng.normal(12, 8)) + (rng.exponential(15) if rng.random() < 0.1 else 0)
                else:
                    atraso = max(-5.0, rng.normal(-1, 2)) + (rng.exponential(8) if rng.random() < 0.1 else 0)
                atraso += ifi * rng.exponential(35)
                pago = None if rng.random() < 0.45 * ifi else venc + pd.Timedelta(days=round(atraso))
                faturas.append(dict(id=fatura_id, cid=cid, emissao=mes, venc=venc,
                                    valor=round(mensalidade * rng.uniform(0.98, 1.02), 2), pago=pago))

            # --- Risco de cancelamento no mês ---
            def maxlag(k: str) -> float:
                # O cliente decide depois de conviver com o problema: o desgaste acumula
                # (pesa mais o mês anterior e os dois antes dele)
                def i(d: int) -> float:
                    return intensidade(k, m - d)[0] if m - d >= 0 else 0.0
                return min(1.0, 0.15 * i(0) + 0.6 * i(1) + 0.35 * i(2) + 0.2 * i(3))

            T = maxlag("tec") * sens_tec
            F = maxlag("fric")
            P = maxlag("fin") * (0.6 if publico else 1.0)
            meses_casa = max(0, (mes - inicio).days / 30.4)
            k_ren = int(np.ceil(max(meses_casa, 0.01) / prazo))
            renov = inicio + pd.DateOffset(months=k_ren * prazo)
            R = 1.0 if 0 <= (renov - mes).days <= 60 else 0.0
            contrib = dict(tec=6.0 * T, fric=5.6 * F, fin=5.6 * P, ren=1.2 * R, base=0.5)
            logit = -6.5 + contrib["tec"] + contrib["fric"] + contrib["fin"] + contrib["ren"] \
                - 0.15 * np.log1p(meses_casa) - 0.3 * publico
            if rng.random() < _sigmoid(logit):
                pesos_m = np.array(list(contrib.values()))
                k = list(contrib)[rng.choice(len(contrib), p=pesos_m / pesos_m.sum())]
                opcoes = MOTIVOS[k]
                if k == "base" and not publico:
                    opcoes = opcoes[:2]
                dia = ativo_desde + pd.Timedelta(minutes=int(rng.integers(0, dias_mes * 1440)))
                deal_id += 1
                registro = dict(id=deal_id, cid=cid, nome=nome, solicitado=dia, motivo=rng.choice(opcoes),
                                canal=rng.choice(["CALL", "EMAIL", "WEB"], p=[0.5, 0.35, 0.15]))
                cancelado_em = dia
                if dia < CORTE:
                    cancelamentos.append(registro)
                elif dia < CORTE + pd.Timedelta(days=HORIZONTE_GABARITO_DIAS):
                    gabarito.append(registro)

        # Corta eventos depois do pedido de cancelamento
        if cancelado_em is not None:
            ids_hosts = {h["hostid"] for h in hosts}
            quedas[:] = [q for q in quedas if not (q["hostid"] in ids_hosts and q["inicio"] >= cancelado_em)]
            chamados[:] = [c for c in chamados if not (c["cid"] == cid and c["aberto"] >= cancelado_em)]

    return _exportar(clientes, pontos, quedas, chamados, faturas, cancelamentos, gabarito, rng)


def _exportar(clientes, pontos, quedas, chamados, faturas, cancelamentos, gabarito, rng) -> dict[str, pd.DataFrame]:
    """Escreve cada tabela com os nomes de campos e formatos que a API de cada sistema devolve."""
    out: dict[str, pd.DataFrame] = {}

    # Bitrix24 - empresas (crm.company.list com campos personalizados UF_CRM_*)
    out["bitrix24/empresas"] = pd.DataFrame([{
        "ID": c["id"], "TITLE": c["nome"], "COMPANY_TYPE": "CUSTOMER", "INDUSTRY": c["segmento"],
        "ADDRESS_CITY": c["cidade"], "UF_CRM_EMPRESA_GRUPO": c["empresa"],
        "UF_CRM_TIPO_CLIENTE": "Público" if c["publico"] else "Privado",
        "UF_CRM_INICIO_CONTRATO": _iso(c["inicio"]), "UF_CRM_PRAZO_MESES": c["prazo"],
        "UF_CRM_MENSALIDADE": f"{c['mensalidade']:.2f}|BRL",
    } for c in clientes])

    # Bitrix24 - chamados (processo inteligente via crm.item.list)
    out["bitrix24/chamados"] = pd.DataFrame([{
        "id": c["id"], "title": f"{c['cat']} - chamado {c['id']}", "companyId": c["cid"],
        "ufCrmPontoHost": c["host"], "ufCrmCategoria": c["cat"], "ufCrmPrioridade": c["prio"],
        "ufCrmCanal": c["canal"], "createdTime": _iso(c["aberto"]),
        "ufCrmFechadoEm": _iso(c["fechado"]) if c["fechado"] < CORTE else "",
        "stageId": "DT1036_12:SUCCESS" if c["fechado"] < CORTE else "DT1036_12:NEW",
        "ufCrmReaberto": "Y" if c["reaberto"] else "N", "ufCrmCsat": "" if c["csat"] is None else c["csat"],
    } for c in chamados if c["aberto"] < CORTE])

    # Bitrix24 - cancelamentos (negócios no funil "Cancelamentos", CATEGORY_ID=4)
    def deal(r):
        return {"ID": r["id"], "TITLE": f"Cancelamento - {r['nome']}", "COMPANY_ID": r["cid"], "CATEGORY_ID": 4,
                "STAGE_ID": "C4:WON" if r["solicitado"] + pd.Timedelta(days=30) < CORTE else "C4:NEW",
                "DATE_CREATE": _iso(r["solicitado"]), "UF_CRM_MOTIVO_CANCELAMENTO": r["motivo"],
                "SOURCE_ID": r["canal"]}
    out["bitrix24/cancelamentos"] = pd.DataFrame([deal(r) for r in cancelamentos])

    # Omie - clientes (o vínculo com o Bitrix24 fica em codigo_cliente_integracao)
    omie_ids = {c["id"]: 2_000_000 + int(rng.integers(100000, 999999)) * 10 + k for k, c in enumerate(clientes)}
    out["omie/clientes"] = pd.DataFrame([{
        "codigo_cliente_omie": omie_ids[c["id"]], "codigo_cliente_integracao": str(c["id"]),
        "razao_social": c["nome"], "cnpj_cpf": "**.***.***/0001-**", "cidade": c["cidade"].upper() + " (RN)",
    } for c in clientes])

    # Omie - contas a receber (ListarContasReceber)
    linhas = []
    for f in faturas:
        if f["emissao"] >= CORTE:
            continue
        pago = f["pago"] if f["pago"] is not None and f["pago"] < CORTE else None
        if pago is not None:
            status = "RECEBIDO"
        elif f["venc"] < CORTE:
            status = "ATRASADO"
        else:
            status = "A VENCER"
        linhas.append({"codigo_lancamento_omie": f["id"], "codigo_cliente_fornecedor": omie_ids[f["cid"]],
                       "data_emissao": _br(f["emissao"]), "data_vencimento": _br(f["venc"]),
                       "valor_documento": f["valor"], "status_titulo": status, "data_recebimento": _br(pago)})
    out["omie/contas_receber"] = pd.DataFrame(linhas)

    # Zabbix - hosts (host.get com tags) e problemas (event.get, source=0)
    out["zabbix/hosts"] = pd.DataFrame(pontos)
    out["zabbix/problemas"] = pd.DataFrame([{
        "eventid": q["eventid"], "hostid": q["hostid"], "name": q["name"], "severity": q["severity"],
        "clock": _unix(q["inicio"]), "r_clock": _unix(q["fim"]) if q["fim"] < CORTE else 0,
    } for q in quedas if q["inicio"] < CORTE])

    # Gabarito: cancelamentos que acontecem depois do corte (fica FORA da base)
    out["gabarito/cancelamentos_futuros"] = pd.DataFrame([{
        "cliente_id": r["cid"], "solicitado_em": r["solicitado"].strftime("%Y-%m-%d"), "motivo": r["motivo"],
    } for r in gabarito], columns=["cliente_id", "solicitado_em", "motivo"])
    return out


def salvar(tabelas: dict[str, pd.DataFrame], destino: Path) -> None:
    for nome, df in tabelas.items():
        caminho = destino / f"{nome}.csv"
        caminho.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(caminho, index=False)


def main() -> None:
    ap = argparse.ArgumentParser(description="Gera a base fictícia do desafio")
    ap.add_argument("--clientes", type=int, default=600)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--saida", type=Path, default=Path("data"))
    a = ap.parse_args()
    tabelas = simular(a.clientes, a.seed)
    raw = {k: v for k, v in tabelas.items() if not k.startswith("gabarito/")}
    salvar(raw, a.saida / "raw")
    salvar({k: v for k, v in tabelas.items() if k.startswith("gabarito/")}, a.saida)
    for k, v in tabelas.items():
        print(f"{k:32s} {len(v):>7d} linhas")


if __name__ == "__main__":
    main()
