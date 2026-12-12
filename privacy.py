"""Privacy utilities for future real-source ingestion and model export."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
from collections.abc import Iterable

import pandas as pd


DIRECT_IDENTIFIER_NAMES = re.compile(r'(nome|name|email|telefone|phone|cpf|cnpj|endereco|address|contato|solicitante|(^|_)(id|identifier)$)', re.I)


def pseudonymize_id(value: object, secret: str | None = None) -> str:
    """Stable one-way HMAC token; requires a deployment-managed key."""
    key = secret if secret is not None else os.getenv('PSEUDONYMIZATION_KEY', '')
    if len(key) < 16:
        raise ValueError('Configure PSEUDONYMIZATION_KEY com pelo menos 16 caracteres; não use chave embutida no código.')
    digest = hmac.new(key.encode('utf-8'), str(value).encode('utf-8'), hashlib.sha256).hexdigest()
    return digest[:24]


def pseudonymize_column(values: Iterable[object], secret: str | None = None) -> list[str]:
    return [pseudonymize_id(value, secret) for value in values]


def training_export(frame: pd.DataFrame) -> pd.DataFrame:
    """Drop direct-identifier columns before model fitting/export."""
    drop = [column for column in frame.columns if DIRECT_IDENTIFIER_NAMES.search(str(column))]
    return frame.drop(columns=drop, errors='ignore').copy()
