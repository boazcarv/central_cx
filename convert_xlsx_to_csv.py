"""Convert the supplied fictional XLSX package into CSV input for CsvConnector."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from connectors import SOURCE_FILES


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", required=True, type=Path, help="Diretório com as planilhas fictícias .xlsx")
    parser.add_argument("--output-dir", required=True, type=Path, help="Diretório de saída dos arquivos .csv")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    for source, csv_name in SOURCE_FILES.items():
        xlsx_path = args.input_dir / f"{source}.xlsx"
        if not xlsx_path.is_file():
            raise FileNotFoundError(f"Planilha de origem não encontrada: {xlsx_path}")
        frame = pd.read_excel(xlsx_path, engine="openpyxl")
        output_path = args.output_dir / csv_name
        frame.to_csv(output_path, index=False, encoding="utf-8-sig")
        print(f"{source}: {len(frame):,} linhas → {output_path}")


if __name__ == "__main__":
    main()
