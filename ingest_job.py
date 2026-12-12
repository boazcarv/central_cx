"""One-shot or daily ingestion job for CSV or configured REST adapters."""
from __future__ import annotations

import settings  # loads optional project .env before environment-dependent configuration

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from contextlib import nullcontext
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent


def default_source_dir() -> Path:
    env = os.getenv('CSV_SOURCE_DIR')
    if env:
        return Path(env)
    sibling = HERE.parent / 'datasets_pacote_alunos_v1' / 'csv'
    return sibling if sibling.exists() else HERE / 'source_csv'


def run_once(source_mode: str, source_dir: Path | None, snapshot: Path, train_output: Path, retrain: bool = False, as_of: str | None = None, data_origin: str | None = None) -> dict:
    snapshot = snapshot.resolve()
    train_output = train_output.resolve()
    effective_as_of = as_of or os.getenv('SNAPSHOT_AS_OF')
    if source_mode == 'rest' and not effective_as_of:
        effective_as_of = datetime.now().astimezone().date().isoformat()
    if effective_as_of:
        try:
            datetime.strptime(effective_as_of, '%Y-%m-%d')
        except ValueError as exc:
            raise ValueError('as_of deve estar no formato YYYY-MM-DD.') from exc
    effective_origin = data_origin or ('rest_api' if source_mode == 'rest' else 'fictitious_csv')
    if source_mode == 'csv':
        if source_dir is None or not source_dir.is_dir():
            raise FileNotFoundError(f'Diretório CSV não encontrado: {source_dir}')
        source_context = nullcontext(str(source_dir.resolve()))
    elif source_mode == 'rest':
        source_context = tempfile.TemporaryDirectory(prefix='central-cx-rest-')
    else:
        raise ValueError('source_mode deve ser csv ou rest')

    lock_path = HERE / '.ingest.lock'
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise RuntimeError('Outro job de ingestão já está executando.') from exc
    started = datetime.now().astimezone()
    t0 = time.monotonic()
    try:
        with source_context as source_path:
            source_path = Path(source_path)
            if source_mode == 'rest':
                subprocess.run([
                    sys.executable, str(HERE / 'export_sources.py'), '--mode', 'rest', '--output-dir', str(source_path),
                ], cwd=HERE, check=True)
            builder = [
                sys.executable, str(HERE / 'build_snapshot.py'), '--source-dir', str(source_path), '--output', str(snapshot),
                '--data-origin', effective_origin,
            ]
            if effective_as_of:
                builder.extend(['--as-of', effective_as_of])
            if retrain:
                builder.extend(['--training-output', str(train_output)])
            subprocess.run(builder, cwd=HERE, check=True)
        if retrain:
            subprocess.run([sys.executable, str(HERE / 'train_model.py'), '--input', str(train_output)], cwd=HERE, check=True)
        result = {
            'status': 'ok', 'started_at': started.isoformat(),
            'finished_at': datetime.now().astimezone().isoformat(),
            'duration_seconds': round(time.monotonic() - t0, 2),
            'source_mode': source_mode, 'source_dir': str(source_dir) if source_dir else None,
            'data_origin': effective_origin, 'as_of': effective_as_of or os.getenv('SNAPSHOT_AS_OF', '2026-08-31'),
            'snapshot': str(snapshot), 'training_snapshots': str(train_output) if retrain else None,
            'model_retrained': retrain,
        }
        (HERE / 'ingest_status.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return result
    except Exception as exc:
        result = {
            'status': 'error', 'started_at': started.isoformat(),
            'finished_at': datetime.now().astimezone().isoformat(),
            'duration_seconds': round(time.monotonic() - t0, 2),
            'source_mode': source_mode, 'error_type': type(exc).__name__, 'error': 'Falha na execução; consulte logs protegidos do processo.'
        }
        (HERE / 'ingest_status.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        raise
    finally:
        os.close(fd)
        lock_path.unlink(missing_ok=True)


def seconds_until(hour: int, minute: int) -> float:
    now = datetime.now().astimezone()
    next_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if next_run <= now:
        next_run += timedelta(days=1)
    return (next_run - now).total_seconds()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-mode', choices=['csv','rest'], default='csv')
    parser.add_argument('--source-dir', type=Path, default=default_source_dir(), help='Diretório CSV; não usado em REST')
    parser.add_argument('--snapshot', type=Path, default=Path(os.getenv('SNAPSHOT_PATH', HERE / 'data.json')))
    parser.add_argument('--training-output', type=Path, default=HERE / 'training_snapshots.csv')
    parser.add_argument('--as-of', default=os.getenv('SNAPSHOT_AS_OF'), help='Data inclusiva YYYY-MM-DD; REST usa hoje se omitida, CSV usa o corte demonstrativo')
    parser.add_argument('--data-origin', choices=['fictitious_csv','external_csv','rest_api'], help='Rótulo de procedência gravado no snapshot')
    parser.add_argument('--daily', action='store_true', help='Executa continuamente uma vez ao dia')
    parser.add_argument('--hour', type=int, default=2, help='Hora local do job diário (0–23)')
    parser.add_argument('--minute', type=int, default=0, help='Minuto local do job diário')
    parser.add_argument('--retrain', action='store_true', help='Reconstrói snapshots históricos e re-treina challenger (não diário por padrão)')
    args = parser.parse_args()
    if args.source_mode == 'csv' and not args.source_dir.is_dir():
        parser.error(f'Diretório CSV não encontrado: {args.source_dir}')
    if args.daily and not 0 <= args.hour <= 23:
        parser.error('--hour deve estar entre 0 e 23')
    if args.daily and not 0 <= args.minute <= 59:
        parser.error('--minute deve estar entre 0 e 59')

    def execute():
        return run_once(
            args.source_mode, args.source_dir if args.source_mode == 'csv' else None,
            args.snapshot, args.training_output, args.retrain, args.as_of, args.data_origin,
        )

    if not args.daily:
        print(json.dumps(execute(), ensure_ascii=False, indent=2))
        return
    print(f'Job diário armado para {args.hour:02d}:{args.minute:02d} no fuso local; modo={args.source_mode}.')
    while True:
        time.sleep(seconds_until(args.hour, args.minute))
        try:
            print(json.dumps(execute(), ensure_ascii=False))
        except Exception as exc:
            print(f'Job falhou ({type(exc).__name__}); mantendo versão anterior e tentando no próximo ciclo.', file=sys.stderr)


if __name__ == '__main__':
    main()
