"""Exporta las tablas del repositorio a archivos CSV planos.

Genera en ``data/csv/`` un archivo por tabla de la base SQLite mas una copia
del respaldo local del indice ONI, para poder revisar, compartir y documentar
los datos que alimentan el dashboard sin depender de la base binaria.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from database import DATA_DIR, DB_PATH, TABLAS, read_table

CSV_DIR = DATA_DIR / "csv"
ONI_REFERENCIA = DATA_DIR / "oni_referencia.csv"


def exportar_tabla(tabla: str, csv_dir: Path | str = CSV_DIR,
                   db_path: Path | str = DB_PATH) -> Path:
    """Escribe una tabla de la base como CSV y devuelve la ruta generada."""
    df = read_table(tabla, db_path)
    destino = Path(csv_dir) / f"{tabla}.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino, index=False, encoding="utf-8", date_format="%Y-%m-%d")
    return destino


def copiar_oni_referencia(csv_dir: Path | str = CSV_DIR,
                           origen: Path | str = ONI_REFERENCIA) -> Path | None:
    """Copia el respaldo local del ONI al directorio de CSV, si existe."""
    origen = Path(origen)
    if not origen.exists():
        return None
    destino = Path(csv_dir) / "oni_referencia.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origen, destino)
    return destino


def exportar_todo(csv_dir: Path | str = CSV_DIR,
                  db_path: Path | str = DB_PATH) -> list[Path]:
    """Exporta todas las tablas del repositorio y el respaldo del ONI."""
    generados = [exportar_tabla(tabla, csv_dir, db_path) for tabla in TABLAS]
    copia = copiar_oni_referencia(csv_dir)
    if copia is not None:
        generados.append(copia)
    return generados


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exporta las tablas a CSV")
    parser.add_argument("--destino", default=str(CSV_DIR),
                        help="directorio donde escribir los CSV")
    parser.add_argument("--db", default=str(DB_PATH),
                        help="ruta de la base de datos SQLite")
    argumentos = parser.parse_args()

    for ruta in exportar_todo(Path(argumentos.destino), Path(argumentos.db)):
        filas = sum(1 for _ in ruta.open(encoding="utf-8")) - 1
        print(f"  {ruta.name:>22}: {filas:>5} filas")
    print("Exportacion de CSV finalizada.")
