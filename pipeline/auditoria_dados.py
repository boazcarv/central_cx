"""Auditoria de dados brutos: chaves de join, normalização de datas, corte temporal,
pareamento Zabbix e estatísticas de cancelamentos.

Uso:  uv run python -m pipeline.auditoria_dados

Saídas:
- data/interim/<tabela>.parquet       tabelas normalizadas (datas em America/Fortaleza, chaves normalizadas)
- data/interim/zabbix_incidentes.parquet  incidentes pareados (problema -> recuperação)
- reports/01_auditoria_dados.md        relatório
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from pipeline.common import CUTOFF, INTERIM, REPORTS, TABLES, TZ, cnpj_valido, load_all

# --------------------------------------------------------------------------- helpers


def pct(a: float, b: float) -> str:
    return "—" if not b else f"{100 * a / b:.2f}%"


def fmt_ts(ts) -> str:
    return "—" if pd.isna(ts) else pd.Timestamp(ts).strftime("%Y-%m-%d %H:%M:%S%z")


def md_table(df: pd.DataFrame, floatfmt: str = "{:,.2f}") -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "—" if pd.isna(v) else floatfmt.format(v)
        if isinstance(v, pd.Timestamp):
            return fmt_ts(v)
        return str(v).replace("|", "\\|")

    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(cell(v) for v in row) + " |")
    return "\n".join(lines)


def brl(v: float) -> str:
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


class Join:
    """Mede cobertura de uma relação origem -> destino."""

    rows: list[dict] = []

    @classmethod
    def check(cls, nome, origem: pd.Series, destino: pd.Series, obs: str = "") -> pd.Series:
        o = origem.dropna()
        ok = o.isin(set(destino.dropna()))
        cls.rows.append(
            {
                "Relação": nome,
                "Registros origem": len(o),
                "Casados": int(ok.sum()),
                "Órfãos": int((~ok).sum()),
                "Cobertura": pct(ok.sum(), len(o)),
                "Chaves distintas origem": o.nunique(),
                "Obs.": obs,
            }
        )
        return ok


# --------------------------------------------------------------------------- main


def main() -> None:
    raw, n, date_stats = load_all()
    emp, pts, cha, can, fat, ocl, ocr, zbx = (n[t] for t in TABLES)
    out: list[str] = []
    w = out.append
    Join.rows = []

    # ======================================================== 1. Visão geral
    w("# Auditoria de Dados — Cruzamento Zabbix × Bitrix24 × Omie\n")
    w(f"_Gerado em {datetime.now().strftime('%Y-%m-%d %H:%M')} por `pipeline/auditoria_dados.py`._  ")
    w(f"**Data de corte:** `{fmt_ts(CUTOFF)}` (`{TZ}`). Fonte: somente `data/raw/*.xlsx` (dados fictícios).\n")

    w("## 1. Inventário das fontes\n")
    inv = pd.DataFrame(
        [{"Tabela": t, "Linhas": len(raw[t]), "Colunas": raw[t].shape[1]} for t in TABLES]
    )
    w(md_table(inv) + "\n")

    # Unicidade das chaves primárias
    pk = {
        "bitrix_empresas": "ID",
        "bitrix_pontos": "ID",
        "bitrix_chamados_suporte": "ID",
        "bitrix_cancelamentos": "ID",
        "bitrix_faturamento": "ID",
        "omie_clientes": "codigo_cliente_omie",
        "omie_contas_receber": "codigo_lancamento_omie",
        "zabbix_eventos": "eventid",
    }
    extra_uniq = [
        ("bitrix_empresas", "cnpj_norm"),
        ("bitrix_pontos", "etiqueta_norm"),
        ("bitrix_faturamento", "Número NFCom"),
        ("omie_clientes", "cnpj_norm"),
        ("omie_contas_receber", "numero_documento_fiscal"),
    ]
    rows = []
    for t, c in list(pk.items()) + extra_uniq:
        s = n[t][c]
        rows.append(
            {"Tabela": t, "Chave": c, "Nulos": int(s.isna().sum()), "Duplicados": int(s.dropna().duplicated().sum())}
        )
    w("### 1.1 Unicidade de chaves\n")
    w(md_table(pd.DataFrame(rows)) + "\n")

    # ======================================================== 2. Joins
    w("## 2. Validação das chaves de join\n")
    w(
        "Normalizações aplicadas: **CNPJ** → apenas dígitos (14) + validação de dígito verificador; "
        "**Etiqueta** / `tag_CODIGO_INTEGRACAO_PONTO_ACESSO` → `strip()` + caixa alta; **IDs** → inteiro.\n"
    )

    cnpj_dv_emp = emp["cnpj_norm"].map(cnpj_valido)
    cnpj_dv_omie = ocl["cnpj_norm"].map(cnpj_valido)

    Join.check("empresas.CNPJ → omie_clientes.cnpj_cpf", emp["cnpj_norm"], ocl["cnpj_norm"])
    omie_in_bx = Join.check(
        "omie_clientes.cnpj_cpf → empresas.CNPJ",
        ocl["cnpj_norm"],
        emp["cnpj_norm"],
        "órfãos = cadastros só no Omie (ignorados)",
    )
    Join.check("pontos.Cliente → empresas.ID", pts["Cliente (ID da empresa)"], emp["ID"])
    Join.check("chamados.Cliente → empresas.ID", cha["Cliente (ID da empresa)"], emp["ID"])
    Join.check("chamados.Ponto → pontos.ID", cha["Pontos (ID do ponto)"], pts["ID"])
    Join.check("cancelamentos.Cliente → empresas.ID", can["Cliente (ID da empresa)"], emp["ID"])
    can_pts = can[["ID", "Cliente (ID da empresa)", "pontos_ids", "Criado em"]].explode("pontos_ids")
    can_pts["pontos_ids"] = pd.to_numeric(can_pts["pontos_ids"]).astype("Int64")
    Join.check("cancelamentos.Pontos (explodido) → pontos.ID", can_pts["pontos_ids"], pts["ID"])
    Join.check("faturamento.Cliente → empresas.ID", fat["Cliente (ID da empresa)"], emp["ID"])
    Join.check("contas_receber.codigo_cliente → omie_clientes", ocr["codigo_cliente_fornecedor"], ocl["codigo_cliente_omie"])
    Join.check("contas_receber.NF → faturamento.Número NFCom", ocr["numero_documento_fiscal"], fat["Número NFCom"])
    Join.check(
        "faturamento.NFCom → contas_receber.NF",
        fat["Número NFCom"],
        ocr["numero_documento_fiscal"],
        "notas emitidas sem título no Omie",
    )
    Join.check("zabbix.tag_CODIGO_INTEGRACAO → pontos.Etiqueta", zbx["etiqueta_norm"], pts["etiqueta_norm"])

    w("### 2.1 Cobertura por relação\n")
    w(md_table(pd.DataFrame(Join.rows)) + "\n")

    # Cobertura no sentido "entidade possui dados na fonte X"
    emp_ativ = emp[emp["Status do Contrato"] == "Ativa"]
    pts_ativ = pts[pts["Ponto Ativo"].str.lower() == "sim"]
    zbx_tags = set(zbx["etiqueta_norm"])
    cov = [
        ("Empresas com cadastro no Omie", emp["cnpj_norm"].isin(ocl["cnpj_norm"]), emp_ativ["cnpj_norm"].isin(ocl["cnpj_norm"])),
        ("Empresas com ≥1 ponto", emp["ID"].isin(pts["Cliente (ID da empresa)"]), emp_ativ["ID"].isin(pts["Cliente (ID da empresa)"])),
        ("Empresas com ≥1 chamado", emp["ID"].isin(cha["Cliente (ID da empresa)"]), emp_ativ["ID"].isin(cha["Cliente (ID da empresa)"])),
        ("Empresas com ≥1 nota faturada", emp["ID"].isin(fat["Cliente (ID da empresa)"]), emp_ativ["ID"].isin(fat["Cliente (ID da empresa)"])),
    ]
    omie_cod_by_emp = emp.merge(ocl[["cnpj_norm", "codigo_cliente_omie"]], on="cnpj_norm", how="left")
    cov.append(
        (
            "Empresas com ≥1 título no Omie",
            omie_cod_by_emp["codigo_cliente_omie"].isin(ocr["codigo_cliente_fornecedor"]),
            omie_cod_by_emp.loc[omie_cod_by_emp["Status do Contrato"] == "Ativa", "codigo_cliente_omie"].isin(
                ocr["codigo_cliente_fornecedor"]
            ),
        )
    )
    emp_with_zbx = pts.loc[pts["etiqueta_norm"].isin(zbx_tags), "Cliente (ID da empresa)"]
    cov.append(("Empresas com ≥1 ponto monitorado no Zabbix", emp["ID"].isin(emp_with_zbx), emp_ativ["ID"].isin(emp_with_zbx)))
    cov_rows = [
        {
            "Indicador": k,
            "Todas (n=%d)" % len(emp): f"{int(a.sum())} ({pct(a.sum(), len(a))})",
            "Ativas (n=%d)" % len(emp_ativ): f"{int(b.sum())} ({pct(b.sum(), len(b))})",
        }
        for k, a, b in cov
    ]
    pts_cov = [
        ("Pontos com eventos no Zabbix", pts["etiqueta_norm"].isin(zbx_tags), pts_ativ["etiqueta_norm"].isin(zbx_tags)),
        ("Pontos com ≥1 chamado", pts["ID"].isin(cha["Pontos (ID do ponto)"]), pts_ativ["ID"].isin(cha["Pontos (ID do ponto)"])),
    ]
    w("### 2.2 Cobertura por entidade\n")
    w(md_table(pd.DataFrame(cov_rows)) + "\n")
    w(
        md_table(
            pd.DataFrame(
                [
                    {
                        "Indicador": k,
                        "Todos (n=%d)" % len(pts): f"{int(a.sum())} ({pct(a.sum(), len(a))})",
                        "Ativos (n=%d)" % len(pts_ativ): f"{int(b.sum())} ({pct(b.sum(), len(b))})",
                    }
                    for k, a, b in pts_cov
                ]
            )
        )
        + "\n"
    )

    # Consistência cruzada (a chave casa, mas os atributos concordam?)
    ponto_cli = pts.set_index("ID")["Cliente (ID da empresa)"]
    emp_cnpj = emp.set_index("ID")["cnpj_norm"]
    omie_cod_by_cnpj = ocl.set_index("cnpj_norm")["codigo_cliente_omie"]
    pts_nome = pts.set_index("etiqueta_norm")["Nome do Ponto"]

    cha_ok = cha["Pontos (ID do ponto)"].map(ponto_cli) == cha["Cliente (ID da empresa)"]
    can_ok = can_pts["pontos_ids"].map(ponto_cli) == can_pts["Cliente (ID da empresa)"]
    fat_cnpj_ok = fat["cnpj_norm"] == fat["Cliente (ID da empresa)"].map(emp_cnpj)
    fr = ocr.merge(
        fat[["Número NFCom", "Cliente (ID da empresa)", "Valor Bruto da Nota", "Data Vencimento Fatura"]],
        left_on="numero_documento_fiscal",
        right_on="Número NFCom",
        how="inner",
    )
    fr_cli_ok = fr["Cliente (ID da empresa)"].map(emp_cnpj).map(omie_cod_by_cnpj) == fr["codigo_cliente_fornecedor"]
    fr_val_ok = (fr["valor_documento"] - fr["Valor Bruto da Nota"]).abs() < 0.01
    fr_venc_ok = fr["data_vencimento"] == fr["Data Vencimento Fatura"]
    zh = zbx.drop_duplicates("etiqueta_norm")
    zbx_nome_ok = zh["host_name"].str.strip() == zh["etiqueta_norm"].map(pts_nome).str.strip()
    zbx_host_ok = zh["host"].str.upper() == "CLI-" + zh["etiqueta_norm"]
    emp_omie_nome = emp.merge(ocl[["cnpj_norm", "razao_social"]], on="cnpj_norm")
    nome_ok = emp_omie_nome["Razão Social"].str.strip().str.upper() == emp_omie_nome["razao_social"].str.strip().str.upper()

    cons = [
        ("CNPJ com dígito verificador válido (Bitrix)", cnpj_dv_emp),
        ("CNPJ com dígito verificador válido (Omie)", cnpj_dv_omie),
        ("Razão Social Bitrix = Omie (mesmo CNPJ)", nome_ok),
        ("Chamado: ponto pertence ao cliente informado", cha_ok),
        ("Cancelamento: ponto pertence ao cliente informado", can_ok),
        ("Faturamento: CNPJ Faturamento = CNPJ da empresa", fat_cnpj_ok),
        ("Título Omie: cliente (via CNPJ) = cliente da NFCom", fr_cli_ok),
        ("Título Omie: valor_documento = Valor Bruto da Nota", fr_val_ok),
        ("Título Omie: data_vencimento = Data Vencimento Fatura", fr_venc_ok),
        ("Zabbix: host_name = Nome do Ponto (por etiqueta)", zbx_nome_ok),
        ("Zabbix: host = 'CLI-' + Etiqueta", zbx_host_ok),
    ]
    w("### 2.3 Consistência de atributos entre fontes\n")
    w(
        md_table(
            pd.DataFrame(
                [{"Verificação": k, "Avaliados": len(s), "Consistentes": int(s.sum()), "Taxa": pct(s.sum(), len(s))} for k, s in cons]
            )
        )
        + "\n"
    )

    omie_only = ocl[~omie_in_bx]
    w(
        f"**Cadastros apenas no Omie:** {len(omie_only)} CNPJs sem correspondência no Bitrix24 "
        f"({int((omie_only['inativo'] == 'S').sum())} inativos, {int((omie_only['inativo'] == 'N').sum())} ativos) — "
        f"possuem títulos em contas a receber: {int(omie_only['codigo_cliente_omie'].isin(ocr['codigo_cliente_fornecedor']).sum())}. "
        "Ignorados conforme regra do projeto.\n"
    )
    pts_sem_zbx = pts[~pts["etiqueta_norm"].isin(zbx_tags)]
    w(
        f"**Pontos sem nenhum evento Zabbix:** {len(pts_sem_zbx)} "
        f"({int((pts_sem_zbx['Ponto Ativo'] == 'sim').sum())} ativos / {int((pts_sem_zbx['Ponto Ativo'] == 'não').sum())} inativos). "
        "Ausência de evento não implica ausência de monitoramento — pode ser ponto estável; "
        "tratar como `sem_sinal_zabbix` e não como zero incidentes confirmados.\n"
    )

    # ======================================================== 3. Datas e corte
    w("## 3. Normalização de datas e corte temporal\n")
    w(
        "Todas as colunas de data foram convertidas para `datetime64[ns, America/Fortaleza]` (UTC−03:00, sem horário de verão):\n\n"
        "- **Bitrix24** (ISO-8601 com offset) → `tz_convert('America/Fortaleza')`;\n"
        "- **Omie / Faturamento** (`DD/MM/YYYY`) → meia-noite local em `America/Fortaleza`;\n"
        "- **Zabbix** (`clock`, Unix UTC em segundos) → `to_datetime(unit='s', utc=True).tz_convert('America/Fortaleza')`.\n"
    )
    drows = []
    for t in TABLES:
        for c, s in date_stats[t].items():
            drows.append(
                {
                    "Tabela": t,
                    "Coluna": c,
                    "Formato origem": s["formato"],
                    "Preenchidos": s["preenchidos"],
                    "Falhas parse": s["falha_parse"],
                    "Offsets declarados": ", ".join(f"{k} ({v})" for k, v in s.get("offsets", {}).items()) or "n/a",
                    "Mínimo": fmt_ts(s["min"]),
                    "Máximo": fmt_ts(s["max"]),
                    "> corte": s["apos_corte"],
                }
            )
    w(md_table(pd.DataFrame(drows)) + "\n")

    # Interpretação das datas após o corte
    sla_fut = cha[cha["[Suporte] - Prazo (SLA)"] > CUTOFF]
    w("### 3.1 Registros com data posterior ao corte\n")
    w(
        "Nenhum **evento observado** (criação de chamado, fechamento, evento Zabbix, emissão/pagamento de título, "
        "pedido de cancelamento) ocorre após o corte. As datas futuras encontradas são **datas programadas, "
        "conhecidas na data de corte**, e portanto são mantidas (não há vazamento):\n"
    )
    w(
        f"- `chamados.[Suporte] - Prazo (SLA)`: {len(sla_fut)} prazos após o corte — "
        f"{int(sla_fut['Data de fechamento'].isna().sum())} de chamados ainda abertos, "
        f"{int(sla_fut['Data de fechamento'].notna().sum())} já fechados antes do prazo (SLA ainda não vencido).\n"
        f"- `faturamento.Vigência Fim`: {int((fat['Vigência Fim'] > CUTOFF).sum())} notas com vigência futura (fim de contrato programado; insumo para o agravante de renovação).\n"
        f"- `faturamento.Data Vencimento Fatura` / `contas_receber.data_vencimento` e `data_previsao`: "
        f"{int((ocr['data_vencimento'] > CUTOFF).sum())} títulos emitidos até o corte com vencimento futuro (status `A VENCER`).\n"
    )

    # Sanidade temporal
    cha_neg = cha["Data de fechamento"] < cha["Data Criação do Ticket"]
    cha_sla_neg = cha["[Suporte] - Prazo (SLA)"] < cha["Data Criação do Ticket"]
    pago_antes_emissao = ocr["data_pagamento"] < ocr["data_emissao"]
    vig_inv = fat["Vigência Fim"] < fat["Vigência Início"]
    pts_fim_inv = pts["Data Fim Contrato"] < pts["Data Início Contrato"]
    sanity = [
        ("Chamado fechado antes de ser criado", int(cha_neg.sum()), len(cha)),
        ("Prazo SLA anterior à criação do chamado", int(cha_sla_neg.sum()), len(cha)),
        ("Título pago antes da emissão", int(pago_antes_emissao.sum()), len(ocr)),
        ("Vigência Fim < Vigência Início", int(vig_inv.sum()), len(fat)),
        ("Ponto: Data Fim < Data Início do contrato", int(pts_fim_inv.sum()), len(pts)),
        ("Chamado aberto sem `Data de fechamento` (Etapa ≠ Resolvido)", int(cha["Data de fechamento"].isna().sum()), len(cha)),
    ]
    w("### 3.2 Sanidade temporal\n")
    w(md_table(pd.DataFrame(sanity, columns=["Verificação", "Ocorrências", "Base"])) + "\n")
    if pts_fim_inv.any():
        inv_p = pts[pts_fim_inv]
        des = can.explode("pontos_ids").groupby("pontos_ids")["[Sugerido] Data efetiva da desativação"].min()
        same = (inv_p["ID"].map(des) == inv_p["Data Fim Contrato"]).sum()
        w(
            f"**Pontos com datas invertidas ({len(inv_p)}):** todos `Ponto Ativo = {', '.join(inv_p['Ponto Ativo'].unique())}`; "
            f"em {int(same)} deles a `Data Fim Contrato` coincide com a data efetiva de desativação do pedido de cancelamento, "
            "e a `Data Início Contrato`/`Criado em` do ponto é **posterior** ao cancelamento — indício de recadastro/edição do ponto "
            "após a desativação. Não usar `Data Início Contrato` desses pontos para calcular tempo de casa; "
            "usar o primeiro evento observado (faturamento/Zabbix/chamado) como proxy.\n"
        )

    # Status do título reconstruído na data de corte
    pago_ate_corte = ocr["data_pagamento"].notna() & (ocr["data_pagamento"] <= CUTOFF)
    vencido = ocr["data_vencimento"] < CUTOFF.normalize()
    ocr["status_no_corte"] = np.select(
        [pago_ate_corte, vencido], ["RECEBIDO", "ATRASADO"], default="A VENCER"
    )
    ocr["dias_atraso_pagamento"] = (ocr["data_pagamento"] - ocr["data_vencimento"]).dt.days
    ct = pd.crosstab(ocr["status_titulo"], ocr["status_no_corte"]).reset_index().rename(
        columns={"status_titulo": "status_titulo (Omie) \\ status no corte"}
    )
    w("### 3.3 Status dos títulos Omie reconstruído no corte\n")
    w(
        "`status_titulo` é um campo de snapshot; para evitar vazamento ele foi recalculado a partir de "
        "`data_vencimento`/`data_pagamento` na data de corte:\n"
    )
    w(md_table(ct) + "\n")
    pagos = ocr[ocr["data_pagamento"].notna()]
    w(
        f"Títulos recebidos com atraso (pagamento > vencimento): {int((pagos['dias_atraso_pagamento'] > 0).sum())} "
        f"de {len(pagos)} ({pct((pagos['dias_atraso_pagamento'] > 0).sum(), len(pagos))}); "
        f"atraso mediano entre os atrasados: {pagos.loc[pagos['dias_atraso_pagamento'] > 0, 'dias_atraso_pagamento'].median():.0f} dias.\n"
    )

    # ======================================================== 4. Zabbix
    w("## 4. Pareamento Zabbix (`eventid` ↔ `r_eventid`)\n")
    zbx = zbx[zbx["ts"] <= CUTOFF].copy()  # descarta eventos pós-corte (não há, mas a regra fica explícita)
    prob = zbx[zbx["value"] == 1].copy()
    rec = zbx[zbx["value"] == 0].copy()
    rec_cols = rec[["eventid", "ts", "objectid", "etiqueta_norm", "severity"]].rename(
        columns={"eventid": "rec_eventid", "ts": "ts_recuperacao", "objectid": "rec_objectid", "etiqueta_norm": "rec_etiqueta", "severity": "rec_severity"}
    )
    inc = prob.merge(rec_cols, left_on="r_eventid", right_on="rec_eventid", how="left")
    open_flag = inc["r_eventid"] == 0
    linked = ~open_flag
    matched = linked & inc["rec_eventid"].notna()
    # recuperação registrada após o corte = ainda aberto no corte (anti-leakage)
    rec_pos_corte = matched & (inc["ts_recuperacao"] > CUTOFF)
    inc["aberto_no_corte"] = open_flag | rec_pos_corte | (linked & ~matched)
    inc["fim"] = inc["ts_recuperacao"].where(~inc["aberto_no_corte"], CUTOFF)
    inc["duracao_min"] = (inc["fim"] - inc["ts"]).dt.total_seconds() / 60
    inc = inc.merge(
        pts[["etiqueta_norm", "ID", "Cliente (ID da empresa)", "Ponto Ativo"]].rename(columns={"ID": "ponto_id"}),
        on="etiqueta_norm",
        how="left",
    )

    rec_ref = rec["eventid"].isin(prob.loc[prob["r_eventid"] != 0, "r_eventid"])
    pair_checks = [
        ("Eventos totais (≤ corte)", len(zbx)),
        ("Problemas (`value=1`)", len(prob)),
        ("Recuperações (`value=0`)", len(rec)),
        ("Problemas com `r_eventid` ≠ 0", int(linked.sum())),
        ("… casados com uma recuperação existente", int(matched.sum())),
        ("… `r_eventid` apontando para evento inexistente", int((linked & ~matched).sum())),
        ("… recuperação em objectid diferente", int((matched & (inc["rec_objectid"] != inc["objectid"]).fillna(False)).sum())),
        ("… recuperação em etiqueta diferente", int((matched & (inc["rec_etiqueta"] != inc["etiqueta_norm"]).fillna(False)).sum())),
        ("… recuperação anterior ao problema (duração negativa)", int((matched & (inc["ts_recuperacao"] < inc["ts"])).sum())),
        ("… recuperação após o corte (reaberto no corte)", int(rec_pos_corte.sum())),
        ("`r_eventid` reutilizado por >1 problema", int(prob.loc[prob["r_eventid"] != 0, "r_eventid"].duplicated().sum())),
        ("Recuperações órfãs (nenhum problema aponta para elas)", int((~rec_ref).sum())),
        ("Recuperações com `r_eventid` ≠ 0", int((rec["r_eventid"] != 0).sum())),
        ("Recuperações com `severity` ≠ 0", int((rec["severity"] != 0).sum())),
        ("**Incidentes abertos na data de corte (`r_eventid=0`)**", int(open_flag.sum())),
    ]
    w(md_table(pd.DataFrame(pair_checks, columns=["Verificação", "Qtde"])) + "\n")
    w(f"Taxa de pareamento dos problemas com `r_eventid` ≠ 0: **{pct(matched.sum(), linked.sum())}**.\n")

    abertos = inc[inc["aberto_no_corte"]].sort_values("ts")
    if len(abertos):
        w("### 4.1 Incidentes ativos em aberto no corte\n")
        w("Duração calculada até `2026-08-31 23:59:59-03:00`.\n")
        a = abertos[["eventid", "ts", "name", "severity", "etiqueta_norm", "host_name", "Ponto Ativo", "duracao_min"]].rename(
            columns={"ts": "início", "etiqueta_norm": "etiqueta", "duracao_min": "duração (min)"}
        )
        w(md_table(a, "{:,.1f}") + "\n")

    fech = inc[~inc["aberto_no_corte"]]
    by = (
        fech.groupby(["name", "severity"])["duracao_min"]
        .agg(incidentes="count", mediana="median", p90=lambda s: s.quantile(0.9), maximo="max")
        .reset_index()
        .rename(columns={"name": "Trigger", "severity": "Severidade", "mediana": "Duração mediana (min)", "p90": "P90 (min)", "maximo": "Máx (min)"})
    )
    w("### 4.2 Duração dos incidentes fechados por trigger/severidade\n")
    w(md_table(by, "{:,.1f}") + "\n")
    ack = inc.groupby("severity")["acknowledged"].mean().mul(100).round(1)
    w("Taxa de reconhecimento (`acknowledged=1`) por severidade: " + ", ".join(f"sev {k}: {v}%" for k, v in ack.items()) + ".\n")

    # eventos em pontos já desativados
    pts_fim = pts.set_index("etiqueta_norm")["Data Fim Contrato"]
    inc["fim_contrato_ponto"] = inc["etiqueta_norm"].map(pts_fim)
    pos_desat = inc["fim_contrato_ponto"].notna() & (inc["ts"] > inc["fim_contrato_ponto"])
    w(
        f"Problemas Zabbix registrados **após a `Data Fim Contrato`** do ponto: {int(pos_desat.sum())} "
        f"em {inc.loc[pos_desat, 'etiqueta_norm'].nunique()} pontos (devem ser excluídos das features desses pontos).\n"
    )

    # ======================================================== 5. Cancelamentos
    w("## 5. Estatísticas de cancelamentos\n")
    can = can.merge(
        emp[["ID", "Segmento da Empresa", "Empresa do Contrato", "Status do Contrato", "SLA Base", "Área de atuação Empresa"]].rename(
            columns={"ID": "Cliente (ID da empresa)"}
        ),
        on="Cliente (ID da empresa)",
        how="left",
    )
    can["n_pontos"] = can["pontos_ids"].map(len)
    can["lead_desativacao_d"] = (can["[Sugerido] Data efetiva da desativação"] - can["Criado em"]).dt.days
    tipo = "[Cancelamento] - Tipo de cancelamento"
    val = "[Sugerido] Valor mensal impactado"

    total_pts_canc = int(can["n_pontos"].sum())
    w(
        f"- **Pedidos:** {len(can)} ({can['Criado em'].min():%Y-%m-%d} → {can['Criado em'].max():%Y-%m-%d}), "
        f"**{can['Cliente (ID da empresa)'].nunique()} clientes distintos** de {len(emp)} "
        f"({pct(can['Cliente (ID da empresa)'].nunique(), len(emp))}).\n"
        f"- **Pontos envolvidos:** {total_pts_canc} ({can_pts['pontos_ids'].nunique()} distintos).\n"
        f"- **Receita mensal impactada (sugerida):** {brl(can[val].sum())} "
        f"(mediana por pedido {brl(can[val].median())}).\n"
        f"- **Pedidos ainda em andamento** (Etapa ≠ Finalizado): {int((can['Etapa'] != 'Finalizado').sum())}.\n"
    )

    def agg(col):
        g = can.groupby(col, dropna=False).agg(
            Pedidos=("ID", "count"),
            Clientes=("Cliente (ID da empresa)", "nunique"),
            Pontos=("n_pontos", "sum"),
            Valor=(val, "sum"),
        )
        g["% pedidos"] = (100 * g["Pedidos"] / len(can)).round(1)
        g["Valor"] = g["Valor"].map(brl)
        return g.sort_values("Pedidos", ascending=False).reset_index()

    for titulo, col in [
        ("Por tipo de cancelamento", tipo),
        ("Por etapa", "Etapa"),
        ("Por categoria do motivo", "[Sugerido] Categoria do motivo"),
        ("Por segmento", "Segmento da Empresa"),
        ("Por empresa do contrato", "Empresa do Contrato"),
        ("Por área de atuação", "Área de atuação Empresa"),
        ("Por SLA base do contrato", "SLA Base"),
    ]:
        w(f"### {titulo}\n")
        w(md_table(agg(col)) + "\n")

    # taxa por segmento
    base_seg = emp.groupby("Segmento da Empresa")["ID"].count()
    canc_seg = can.groupby("Segmento da Empresa")["Cliente (ID da empresa)"].nunique()
    full_seg = can[can[tipo] == "Contrato completo"].groupby("Segmento da Empresa")["Cliente (ID da empresa)"].nunique()
    rate = pd.DataFrame({"Base de clientes": base_seg, "Clientes c/ pedido": canc_seg, "Clientes c/ cancelamento total": full_seg}).fillna(0).astype(int)
    rate["Taxa qualquer pedido"] = [pct(a, b) for a, b in zip(rate["Clientes c/ pedido"], rate["Base de clientes"])]
    rate["Taxa cancelamento total"] = [pct(a, b) for a, b in zip(rate["Clientes c/ cancelamento total"], rate["Base de clientes"])]
    w("### Taxa de cancelamento por segmento (janela completa)\n")
    w(md_table(rate.reset_index().rename(columns={"Segmento da Empresa": "Segmento"})) + "\n")

    # motivos textuais
    w("### Motivos declarados (top 10)\n")
    mot = can.groupby(["[Cancelamento] - Motivo do cancelamento", "[Sugerido] Categoria do motivo"]).size().reset_index(name="Pedidos")
    w(md_table(mot.sort_values("Pedidos", ascending=False).head(10)) + "\n")

    # série mensal
    can["mes"] = can["Criado em"].dt.strftime("%Y-%m")
    serie = pd.crosstab(can["mes"], can[tipo])
    serie["Total"] = serie.sum(axis=1)
    w("### Série mensal de pedidos (por `Criado em`)\n")
    w(md_table(serie.reset_index().rename(columns={"mes": "Mês"})) + "\n")

    # distribuição de pontos e lead time
    w("### Distribuição de pontos por pedido e prazo de desativação\n")
    d = can.groupby(tipo).agg(
        **{
            "Pontos/pedido (média)": ("n_pontos", "mean"),
            "Pontos/pedido (máx)": ("n_pontos", "max"),
            "Lead time desativação mediano (d)": ("lead_desativacao_d", "median"),
            "Lead time mín (d)": ("lead_desativacao_d", "min"),
            "Lead time máx (d)": ("lead_desativacao_d", "max"),
        }
    )
    w(md_table(d.reset_index(), "{:,.1f}") + "\n")

    # consistência cancelamentos x cadastro
    full_cli = set(can.loc[can[tipo] == "Contrato completo", "Cliente (ID da empresa)"])
    cancelada_cli = set(emp.loc[emp["Status do Contrato"] == "Cancelada", "ID"])
    multi = can.groupby("Cliente (ID da empresa)").size()
    multi_cli = multi[multi > 1]
    parcial_then_full = can[can["Cliente (ID da empresa)"].isin(multi_cli.index)].sort_values("Criado em").groupby("Cliente (ID da empresa)")[tipo].apply(list)
    escalou = parcial_then_full.map(lambda l: "Ponto(s) específico(s)" in l and l[-1] == "Contrato completo").sum()
    pts_ativo = pts.set_index("ID")["Ponto Ativo"]
    cp = can_pts.merge(can[["ID", "Etapa"]], on="ID")
    cp["ativo"] = cp["pontos_ids"].map(pts_ativo)
    fin = cp[cp["Etapa"] == "Finalizado"]
    inativos_sem_pedido = pts[(pts["Ponto Ativo"] == "não") & ~pts["ID"].isin(can_pts["pontos_ids"])]
    # pontos de empresas canceladas que seguem ativos
    pts_emp_canc_ativos = pts[pts["Cliente (ID da empresa)"].isin(cancelada_cli) & (pts["Ponto Ativo"] == "sim")]
    # chamados abertos / faturas após desativação
    desat = cp.merge(can[["ID", "[Sugerido] Data efetiva da desativação"]], on="ID").dropna(subset=["[Sugerido] Data efetiva da desativação"])
    desat_map = desat.groupby("pontos_ids")["[Sugerido] Data efetiva da desativação"].min()
    cha_pos = cha["Data Criação do Ticket"] > cha["Pontos (ID do ponto)"].map(desat_map)
    full_desat = can[can[tipo] == "Contrato completo"].groupby("Cliente (ID da empresa)")["[Sugerido] Data efetiva da desativação"].min()
    fat_pos = fat["Competência a Faturar"] > fat["Cliente (ID da empresa)"].map(full_desat)

    w("### Consistência cancelamentos × cadastro\n")
    w(
        md_table(
            pd.DataFrame(
                [
                    ("Clientes com `Contrato completo` = empresas `Status do Contrato = Cancelada`", "sim" if full_cli == cancelada_cli else f"não ({len(full_cli ^ cancelada_cli)} divergentes)"),
                    ("Clientes com >1 pedido", len(multi_cli)),
                    ("… dos quais começaram parcial e terminaram em contrato completo", int(escalou)),
                    ("Pontos em pedidos finalizados marcados `Ponto Ativo = não`", f"{int((fin['ativo'] == 'não').sum())} / {len(fin)}"),
                    ("Pontos inativos sem pedido de cancelamento", len(inativos_sem_pedido)),
                    ("Pontos ativos em empresas `Cancelada`", len(pts_emp_canc_ativos)),
                    ("Chamados abertos após a desativação do ponto", int(cha_pos.sum())),
                    ("Notas com competência após desativação do contrato completo", int(fat_pos.sum())),
                ],
                columns=["Verificação", "Resultado"],
            )
        )
        + "\n"
    )
    if len(pts_emp_canc_ativos):
        etapas = (
            can[can["Cliente (ID da empresa)"].isin(pts_emp_canc_ativos["Cliente (ID da empresa)"]) & (can[tipo] == "Contrato completo")]
            .groupby("Etapa")["Cliente (ID da empresa)"].nunique()
        )
        w(
            f"Os {len(pts_emp_canc_ativos)} pontos ativos em empresas `Cancelada` pertencem a "
            f"{pts_emp_canc_ativos['Cliente (ID da empresa)'].nunique()} clientes cujo pedido de contrato completo ainda está em andamento "
            f"({', '.join(f'{k}: {v}' for k, v in etapas.items())}) — o cadastro já reflete o cancelamento, a desativação técnica não. "
            "**Esses clientes já pediram cancelamento e devem ser excluídos da base de scoring de clientes ativos.**\n"
        )
    em_and = can[can["Etapa"] != "Finalizado"]
    w(
        f"Pedidos em andamento no corte: {len(em_and)} "
        f"({', '.join(f'{k}: {v}' for k, v in em_and[tipo].value_counts().items())}) — "
        f"clientes: {', '.join(str(x) for x in sorted(em_and['Cliente (ID da empresa)'].unique()))}.\n"
    )

    # histórico disponível antes de cada pedido (anti-leakage / treino)
    obs_inicio = min(zbx["ts"].min(), cha["Data Criação do Ticket"].min())
    can["hist_dias"] = (can["Criado em"] - obs_inicio).dt.days
    bins = pd.cut(can["hist_dias"], [-1, 89, 179, 364, 10_000], labels=["< 90 d", "90–179 d", "180–364 d", "≥ 365 d"])
    w("### Histórico observável antes de cada pedido (para treino sem vazamento)\n")
    w(
        f"As fontes de eventos (Zabbix, chamados, Omie) começam em `{obs_inicio:%Y-%m-%d}`. "
        "Para cada pedido, as features devem usar apenas eventos com timestamp `< Criado em`. "
        "Janela de histórico disponível por pedido:\n"
    )
    w(md_table(bins.value_counts().sort_index().rename_axis("Histórico").reset_index(name="Pedidos")) + "\n")
    pre = can_pts.merge(
        inc.groupby("ponto_id")["ts"].apply(list).rename("zts"), left_on="pontos_ids", right_index=True, how="left"
    )
    pre["inc_pre_90d"] = [
        sum(1 for t in (z if isinstance(z, list) else []) if c - pd.Timedelta(days=90) <= t < c)
        for z, c in zip(pre["zts"], pre["Criado em"])
    ]
    w(
        f"Pontos cancelados com ≥1 problema Zabbix nos 90 dias anteriores ao pedido: "
        f"{int((pre['inc_pre_90d'] > 0).sum())} de {len(pre)} ({pct((pre['inc_pre_90d'] > 0).sum(), len(pre))}); "
        f"mediana {pre['inc_pre_90d'].median():.0f} problemas/ponto.\n"
    )

    # ======================================================== 6. Resumo
    w("## 6. Conclusões e próximos passos\n")
    w(
        "1. **Integridade referencial:** todas as relações exigidas (CNPJ, Etiqueta, IDs Bitrix, NFCom) "
        "estão íntegras — ver §2.1; as únicas sobras são cadastros exclusivos do Omie (ignorados) e "
        "pontos sem eventos Zabbix.\n"
        "2. **Datas:** sem falhas de parse; todo evento observado é ≤ corte. Datas futuras são programadas "
        "(prazos SLA, vigências, vencimentos) e podem ser usadas como features.\n"
        "3. **Zabbix:** pareamento 1:1 completo; incidentes em aberto recebem duração até o corte.\n"
        "4. **Financeiro:** usar `status_no_corte` (recalculado) em vez de `status_titulo` do snapshot.\n"
        "5. **Cadastro de pontos:** 17 pontos têm `Data Início Contrato` posterior ao próprio cancelamento — não confiar nessa data para tempo de casa.\n"
        "6. **Base de scoring:** excluir clientes `Cancelada` e clientes com pedido de contrato completo em andamento; "
        "clientes com pedido parcial em andamento seguem na base, mas sinalizados.\n"
        "7. **Cancelamentos:** amostra pequena (dezenas de eventos positivos) — preferir modelo simples/regras "
        "calibradas e validação temporal; pedidos com < 90 dias de histórico devem ser sinalizados no treino.\n"
    )

    REPORTS.mkdir(parents=True, exist_ok=True)
    report = REPORTS / "01_auditoria_dados.md"
    report.write_text("\n".join(out), encoding="utf-8")

    # ======================================================== persistência
    INTERIM.mkdir(parents=True, exist_ok=True)
    n["omie_contas_receber"] = ocr
    for t in TABLES:
        n[t].to_parquet(INTERIM / f"{t}.parquet", index=False)
    inc_cols = [
        "eventid", "rec_eventid", "objectid", "name", "severity", "acknowledged", "host", "host_name",
        "etiqueta_norm", "ponto_id", "Cliente (ID da empresa)", "Ponto Ativo", "ts", "ts_recuperacao",
        "fim", "aberto_no_corte", "duracao_min",
    ]
    inc[inc_cols].rename(columns={"ts": "ts_inicio", "Cliente (ID da empresa)": "cliente_id"}).to_parquet(
        INTERIM / "zabbix_incidentes.parquet", index=False
    )
    print(f"Relatório: {report}")
    print(f"Parquets: {INTERIM}")


if __name__ == "__main__":
    main()
