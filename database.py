"""Small DB adapter: DuckDB by default, PostgreSQL when DATABASE_URL is set."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb


class PostgresConnectionAdapter:
    """Expose the tiny execute/executemany surface used by api.py."""

    def __init__(self, connection: Any):
        self.connection = connection

    @staticmethod
    def _sql(statement: str) -> str:
        # API statements use positional qmark placeholders for DuckDB.
        return statement.replace('?', '%s')

    def execute(self, statement: str, parameters: Any = None):
        cursor = self.connection.cursor()
        cursor.execute(self._sql(statement), parameters)
        return cursor

    def executemany(self, statement: str, parameters: Any):
        cursor = self.connection.cursor()
        cursor.executemany(self._sql(statement), parameters)
        return cursor


class PostgresContext:
    def __init__(self, url: str):
        self.url = url
        self.connection = None
        self.adapter = None

    def __enter__(self) -> PostgresConnectionAdapter:
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError('DATABASE_URL PostgreSQL requer psycopg[binary].') from exc
        self.connection = psycopg.connect(self.url)
        self.adapter = PostgresConnectionAdapter(self.connection)
        return self.adapter

    def __exit__(self, exc_type, exc, tb) -> bool:
        if self.connection is not None:
            if exc_type is None:
                self.connection.commit()
            else:
                self.connection.rollback()
            self.connection.close()
        return False


def connect(database_url: str | None = None, duckdb_path: str | Path | None = None):
    url = (database_url if database_url is not None else os.getenv('DATABASE_URL', '')).strip()
    if url:
        if not url.startswith(('postgres://', 'postgresql://')):
            raise ValueError('DATABASE_URL deve usar postgres:// ou postgresql://.')
        return PostgresContext(url)
    path = Path(duckdb_path or os.getenv('DUCKDB_PATH', Path(__file__).with_name('central_cx.duckdb')))
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))
