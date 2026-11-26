"""Capa de acceso a datos del proyecto de harina de pescado.

Centraliza la conexion a SQLite, el esquema de tablas y las utilidades
para cargar, consultar y sembrar informacion del repositorio hibrido.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "harina_pescado.db"

TABLAS = (
    "captura",
    "produccion",
    "precios",
    "exportaciones",
    "enso",
    "temporadas_pesca",
    "noticias",
)

SCHEMA = {
    "captura": """
        CREATE TABLE IF NOT EXISTS captura (
            fecha TEXT NOT NULL,
            recurso TEXT NOT NULL,
            zona TEXT NOT NULL,
            toneladas REAL NOT NULL,
            PRIMARY KEY (fecha, recurso, zona)
        )
    """,
    "produccion": """
        CREATE TABLE IF NOT EXISTS produccion (
            fecha TEXT NOT NULL,
            producto TEXT NOT NULL,
            toneladas REAL NOT NULL,
            PRIMARY KEY (fecha, producto)
        )
    """,
    "precios": """
        CREATE TABLE IF NOT EXISTS precios (
            fecha TEXT NOT NULL,
            producto TEXT NOT NULL,
            precio_usd_t REAL NOT NULL,
            fuente TEXT NOT NULL DEFAULT 'BCRP',
            PRIMARY KEY (fecha, producto, fuente)
        )
    """,
    "exportaciones": """
        CREATE TABLE IF NOT EXISTS exportaciones (
            fecha TEXT NOT NULL,
            producto TEXT NOT NULL,
            pais_destino TEXT NOT NULL,
            volumen_t REAL NOT NULL,
            valor_usd REAL NOT NULL,
            PRIMARY KEY (fecha, producto, pais_destino)
        )
    """,
    "enso": """
        CREATE TABLE IF NOT EXISTS enso (
            fecha TEXT NOT NULL,
            oni REAL NOT NULL,
            PRIMARY KEY (fecha)
        )
    """,
    "temporadas_pesca": """
        CREATE TABLE IF NOT EXISTS temporadas_pesca (
            anio INTEGER NOT NULL,
            temporada INTEGER NOT NULL,
            inicio TEXT NOT NULL,
            fin TEXT NOT NULL,
            lmtcp_t REAL,
            desembarque_oficial_t REAL,
            avance_cuota REAL,
            resolucion TEXT,
            fuente TEXT,
            PRIMARY KEY (anio, temporada)
        )
    """,
    "noticias": """
        CREATE TABLE IF NOT EXISTS noticias (
            fecha TEXT NOT NULL,
            fuente TEXT NOT NULL,
            titulo TEXT NOT NULL,
            url TEXT,
            resumen TEXT,
            PRIMARY KEY (fecha, fuente, titulo)
        )
    """,
}


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Devuelve una conexion SQLite con la fila como diccionario."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | str = DB_PATH) -> None:
    """Crea las tablas del repositorio si no existen."""
    with get_connection(db_path) as conn:
        for ddl in SCHEMA.values():
            conn.execute(ddl)
        conn.commit()


def upsert_dataframe(df: pd.DataFrame, table: str, db_path: Path | str = DB_PATH) -> int:
    """Inserta o reemplaza las filas de un DataFrame en una tabla."""
    if df is None or df.empty:
        return 0
    if table not in SCHEMA:
        raise ValueError(f"Tabla desconocida: {table}")
    df = df.copy()
    if "fecha" in df.columns:
        df["fecha"] = pd.to_datetime(df["fecha"]).dt.strftime("%Y-%m-%d")
    init_db(db_path)
    columnas = list(df.columns)
    marcadores = ", ".join("?" for _ in columnas)
    sql = f"INSERT OR REPLACE INTO {table} ({', '.join(columnas)}) VALUES ({marcadores})"
    with get_connection(db_path) as conn:
        conn.executemany(sql, df[columnas].itertuples(index=False, name=None))
        conn.commit()
    return len(df)


def read_table(table: str, db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """Lee una tabla completa como DataFrame con la fecha parseada."""
    if table not in SCHEMA:
        raise ValueError(f"Tabla desconocida: {table}")
    init_db(db_path)
    with get_connection(db_path) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {table}", conn)
    if "fecha" in df.columns:
        df["fecha"] = pd.to_datetime(df["fecha"])
    return df


def table_is_empty(table: str, db_path: Path | str = DB_PATH) -> bool:
    """Indica si una tabla no tiene filas."""
    return len(read_table(table, db_path)) == 0


def vaciar_tablas(tablas: tuple[str, ...] | None = None,
                  db_path: Path | str = DB_PATH) -> None:
    """Elimina las filas de las tablas indicadas (todas por defecto).

    Se usa antes de cargar datos oficiales para descartar los datos
    sinteticos de demostracion.
    """
    tablas = tablas or TABLAS
    init_db(db_path)
    with get_connection(db_path) as conn:
        for tabla in tablas:
            if tabla in SCHEMA:
                conn.execute(f"DELETE FROM {tabla}")
        conn.commit()


def seed_demo_data(db_path: Path | str = DB_PATH, seed: int = 42) -> None:
    """Genera datos sinteticos de demostracion (2015-2026) en la base.

    Sirve para que el dashboard y el analisis funcionen antes de cargar
    los datos oficiales. Debe reemplazarse por informacion real de
    PRODUCE, IMARPE, BCRP, INEI y SUNAT mediante scraper.py o los
    cargadores de datos abiertos.
    """
    rng = np.random.default_rng(seed)
    fechas = pd.date_range("2015-01-01", "2026-06-01", freq="MS")
    meses = np.asarray(fechas.month, dtype=float)

    estacional = 1.0 + 0.35 * np.sin((meses - 4) / 12 * 2 * np.pi)
    tendencia = np.linspace(500_000, 420_000, len(fechas))
    ruido = rng.normal(0, 18_000, len(fechas))
    captura = np.asarray(tendencia * estacional + ruido, dtype=float)

    en_2026 = fechas >= "2026-01-01"
    captura[en_2026] = captura[en_2026] * np.array([0.55, 0.35, 0.28, 0.22, 0.10, 0.05])
    captura = np.clip(captura, 15_000, None).round(0)

    df_captura = pd.DataFrame({
        "fecha": fechas,
        "recurso": "anchoveta",
        "zona": "norte-centro",
        "toneladas": captura,
    })

    rendimiento = 0.23
    produccion_harina = (df_captura["toneladas"] * rendimiento + rng.normal(0, 2_500, len(fechas))).clip(3_000)
    df_produccion = pd.DataFrame({
        "fecha": fechas,
        "producto": "harina",
        "toneladas": produccion_harina.round(0),
    })

    precio_base = 1_400 + np.linspace(0, 260, len(fechas))
    escasez = 1.0 + (df_captura["toneladas"].max() - df_captura["toneladas"]) / df_captura["toneladas"].max() * 0.6
    precio = (precio_base * escasez + rng.normal(0, 45, len(fechas))).clip(900)
    df_precios = pd.DataFrame({
        "fecha": fechas,
        "producto": "harina",
        "precio_usd_t": precio.round(1),
        "fuente": "BCRP",
    })

    destinos = ["China", "Japón", "Alemania", "Vietnam", "Chile", "España"]
    pesos = np.array([0.45, 0.15, 0.12, 0.11, 0.09, 0.08])
    filas = []
    for fecha, prod in zip(df_produccion["fecha"], df_produccion["toneladas"]):
        exportado = prod * 0.85
        precios_mes = float(df_precios.loc[df_precios["fecha"] == fecha, "precio_usd_t"].iloc[0])
        volumen = exportado * pesos * (1 + rng.normal(0, 0.05, len(pesos)))
        for pais, vol in zip(destinos, volumen):
            filas.append({
                "fecha": fecha,
                "producto": "harina",
                "pais_destino": pais,
                "volumen_t": round(float(vol), 1),
                "valor_usd": round(float(vol) * precios_mes, 1),
            })
    df_export = pd.DataFrame(filas)

    noticias = pd.DataFrame([
        {"fecha": "2026-06-10", "fuente": "PRODUCE",
         "titulo": "PRODUCE suspende actividades extractivas de anchoveta en la zona norte-centro",
         "url": "https://www.gob.pe/produce",
         "resumen": "Resolución Ministerial N° 00162-2026-PRODUCE aplica el enfoque precautorio."},
        {"fecha": "2026-05-25", "fuente": "IMARPE",
         "titulo": "Condiciones oceanográficas cálidas persisten en la región norte-centro",
         "url": "https://www.gob.pe/imarpe",
         "resumen": "Alta incidencia de juveniles y vulnerabilidad del stock."},
        {"fecha": "2026-04-09", "fuente": "PRODUCE",
         "titulo": "Inicia la primera temporada de pesca de anchoveta 2026",
         "url": "https://www.gob.pe/produce",
         "resumen": "Resolución Ministerial N° 000085-2026-PRODUCE."},
    ])

    init_db(db_path)
    upsert_dataframe(df_captura, "captura", db_path)
    upsert_dataframe(df_produccion, "produccion", db_path)
    upsert_dataframe(df_precios, "precios", db_path)
    upsert_dataframe(df_export, "exportaciones", db_path)
    upsert_dataframe(noticias, "noticias", db_path)


if __name__ == "__main__":
    init_db()
    seed_demo_data()
    for tabla in TABLAS:
        print(f"{tabla:>15}: {len(read_table(tabla)):>5} filas")
