"""Export configured REST adapters to the canonical CSV hand-off directory."""
from __future__ import annotations

import argparse
from pathlib import Path

from connectors import SOURCE_FILES, CsvConnector
from rest_connectors import Bitrix24Connector, OmieConnector, ZabbixConnector

BITRIX_SOURCES = {'bitrix_empresas','bitrix_pontos','bitrix_chamados_suporte','bitrix_cancelamentos','bitrix_faturamento'}
OMIE_SOURCES = {'omie_clientes','omie_contas_receber'}


def export_rest(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    bitrix, omie, zabbix = Bitrix24Connector(), OmieConnector(), ZabbixConnector()
    for source, filename in SOURCE_FILES.items():
        if source in BITRIX_SOURCES:
            frame = bitrix.read(source)
        elif source in OMIE_SOURCES:
            frame = omie.read(source)
        elif source == 'zabbix_eventos':
            frame = zabbix.read(source)
        else:
            raise KeyError(f'Fonte sem adaptador configurado: {source}')
        if frame.empty:
            raise ValueError(f'A fonte REST {source} retornou zero linhas; interrompendo antes de publicar snapshot vazio.')
        frame.to_csv(output_dir / filename, index=False, encoding='utf-8-sig')
        print(f'{source}: {len(frame):,} linhas exportadas')


def copy_csv(source_dir: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    connector = CsvConnector(source_dir)
    for source, frame in connector.read_all().items():
        frame.to_csv(output_dir / SOURCE_FILES[source], index=False, encoding='utf-8-sig')
        print(f'{source}: {len(frame):,} linhas copiadas')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['rest','csv'], default='rest')
    parser.add_argument('--source-dir', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    if args.mode == 'rest':
        export_rest(args.output_dir)
    else:
        if not args.source_dir or not args.source_dir.is_dir():
            parser.error('--source-dir é obrigatório e deve existir no modo csv')
        copy_csv(args.source_dir, args.output_dir)


if __name__ == '__main__':
    main()
