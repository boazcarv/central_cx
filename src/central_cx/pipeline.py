"""Roda tudo de ponta a ponta:

1. extrai das fontes (CSV hoje, API depois) e valida no modelo canônico
2. monta fotos mensais com rótulo ("cancelou nos 60 dias seguintes?")
3. backtest: calibra e treina no passado, mede nos meses seguintes
4. treina a versão final com todo o histórico rotulado e pontua os clientes ativos hoje
5. explica cada nota, escolhe a ação e grava no banco

Uso:  python -m central_cx.pipeline [--data-ref AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import __version__, armazenamento, avaliacao, features, playbooks, pontuacao, regras
from .config import caminho_banco, caminho_dados, carregar
from .ingestao import extrair_tudo
from .modelo import treinar

log = logging.getLogger("central_cx")


def _data_ref(tabelas: dict[str, pd.DataFrame], cfg: dict) -> pd.Timestamp:
    if cfg.get("data_referencia", "auto") != "auto":
        return pd.Timestamp(cfg["data_referencia"])
    ultimo = max(tabelas["quedas"]["inicio"].max(), tabelas["chamados"]["aberto_em"].max(),
                 tabelas["pagamentos"]["emissao"].max())
    return (ultimo + pd.Timedelta(days=1)).normalize()


def executar(data_ref: str | None = None, diretorio_csv: Path | None = None, banco: Path | None = None) -> dict:
    cfg = carregar("modelo")
    cfg_pb = carregar("playbooks")
    tol = cfg["tolerancia_atraso_dias"]
    H = int(cfg["horizonte_dias"])

    tabelas, qualidade = extrair_tudo(diretorio_csv=diretorio_csv)
    for aviso in qualidade.avisos:
        log.warning(aviso)
    t_ref = pd.Timestamp(data_ref) if data_ref else _data_ref(tabelas, cfg)
    log.info("Data de referência: %s", t_ref.date())

    # Fotos mensais com rótulo completo (t + horizonte <= hoje)
    datas = [d for d in pd.date_range(cfg["primeiro_snapshot"], t_ref, freq="MS")
             if d + pd.Timedelta(days=H) <= t_ref]
    fotos = features.historico(tabelas, datas, H, tol)
    log.info("Fotos de treino: %d (%d cancelamentos)", len(fotos), int(fotos["cancelou"].sum()))

    # --- Backtest no tempo ---
    datas_teste = datas[-int(cfg["meses_backtest"]):]
    corte_treino = datas_teste[0] - pd.Timedelta(days=H)
    treino_bt = fotos[fotos["data_ref"] <= corte_treino]
    teste_bt = fotos[fotos["data_ref"].isin(datas_teste)].reset_index(drop=True)
    regras_bt = regras.calibrar(cfg["regras"], treino_bt)
    modelo_bt = treinar(treino_bt, cfg["modelo"])
    notas_bt = pontuacao.pontuar(teste_bt, regras_bt, modelo_bt, cfg)
    metricas = avaliacao.avaliar(notas_bt, teste_bt, cfg["categorias_motivo"])
    metricas["treino"] = {"fotos": len(treino_bt), "cancelamentos": int(treino_bt["cancelou"].sum()),
                          "ate": str(corte_treino.date())}

    # --- Versão final ---
    regras_final = regras.calibrar(cfg["regras"], fotos)
    modelo_final = treinar(fotos, cfg["modelo"])
    prep = features.preparar(tabelas)
    atuais = features.calcular(prep, t_ref, tol)
    notas = pontuacao.pontuar(atuais, regras_final, modelo_final, cfg)
    acoes = playbooks.sugerir(notas, tabelas["clientes"], cfg_pb)
    notas = notas.merge(acoes, on="cliente_id")

    gabarito_csv = caminho_dados("gabarito", "cancelamentos_futuros.csv")
    gabarito = pd.read_csv(gabarito_csv) if gabarito_csv.exists() else None
    metricas["validacao_cega"] = avaliacao.validacao_cega(notas, gabarito)

    # Evolução da nota nos últimos 6 meses (para a ficha do cliente)
    ult = [d for d in pd.date_range(t_ref - pd.DateOffset(months=6), t_ref, freq="MS") if d < t_ref]
    evol = []
    for d in ult:
        f = features.calcular(prep, d, tol)
        n = pontuacao.pontuar(f, regras_final, modelo_final, cfg)
        evol.append(n[["cliente_id", "nota", "faixa", "motivo_principal"]].assign(data_ref=d))
    evol.append(notas[["cliente_id", "nota", "faixa", "motivo_principal"]].assign(data_ref=t_ref))
    evolucao = pd.concat(evol, ignore_index=True)

    regras_df = pd.DataFrame([r.__dict__ for r in regras_final])
    coef_df = pd.DataFrame({"variavel": list(modelo_final.coef), "coeficiente": list(modelo_final.coef.values())})
    metadados = {
        "data_ref": str(t_ref.date()), "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "versao": __version__, "horizonte_dias": H, "fonte": carregar("fontes").get("modo", "csv"),
        "qualidade": qualidade.como_dict(), "faixas": cfg["faixas"], "pesos_nota": cfg["pesos_nota"],
        "variaveis_retiradas": modelo_final.retiradas, "variaveis_controle": modelo_final.controles,
    }
    documentos = pd.DataFrame({"chave": ["metricas", "metadados"],
                               "valor": [json.dumps(metricas, ensure_ascii=False, default=str),
                                         json.dumps(metadados, ensure_ascii=False, default=str)]})
    destino = banco or caminho_banco()
    armazenamento.salvar({**tabelas, "features_atuais": atuais, "notas_atuais": notas,
                          "evolucao_notas": evolucao, "regras_calibradas": regras_df,
                          "coeficientes": coef_df, "documentos": documentos}, destino)
    log.info("Banco gravado em %s", destino)
    return {"metadados": metadados, "metricas": metricas, "notas": notas}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Roda o pipeline da Central Inteligente de Experiência do Cliente")
    ap.add_argument("--data-ref", help="data de referência (AAAA-MM-DD); padrão: automática")
    a = ap.parse_args()
    r = executar(a.data_ref)
    m = r["metricas"]
    h = m["abordagens"]["Híbrido"]
    print(f"\nBacktest {m['periodo'][0]} a {m['periodo'][1]}: AUC {h['auc']}, "
          f"lista de {h['lista_por_mes']} clientes/mês acertou {h['acertos_na_lista']} de {h['cancelamentos']} "
          f"cancelamentos ({h['lift']}x o acaso)")
    print(f"Motivo certo em {m['motivo']['acertos']} de {m['motivo']['avaliados']} casos")
    print(r["notas"]["faixa"].value_counts().to_string())


if __name__ == "__main__":
    main()
