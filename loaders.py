"""Carga de datos abiertos oficiales al repositorio del proyecto.

Conecta la API de BCRPData para traer precios, exportaciones y captura de
anchoveta, e incorpora un cargador para los consolidados de exportacion de
SUNAT. Los datos oficiales reemplazan a los datos sinteticos de demostracion.
"""

from __future__ import annotations

import argparse
import io
import re
from pathlib import Path

import pandas as pd
import requests

from database import DATA_DIR, DB_PATH, upsert_dataframe, vaciar_tablas

BCRP_API = "https://estadisticas.bcrp.gob.pe/estadisticas/series/api"
HEADERS = {"User-Agent": "ProyectoHarinaPescadoBot/1.0 (uso academico)"}

ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
ONI_REFERENCIA = DATA_DIR / "oni_referencia.csv"

RENDIMIENTO_HARINA = 0.23

# Teleras de pesca de anchoveta (Zona Norte-Centro, consumo humano indirecto)
# publicadas por PRODUCE. Cada temporada indica el inicio y la conclusion de la
# extraccion, el Limite Maximo Total de Captura Permisible (LMTCP) y la
# resolucion ministerial que la autoriza. Las temporadas sin resolucion
# documentada usan la ventana estandar de la norma (T1: abril-julio,
# T2: noviembre-enero) y se marcan con fuente "estandar".
TEMPORADAS_PESCA = [
    {"anio": 2015, "temporada": 2, "inicio": "2015-11-17", "fin": "2016-01-31",
     "lmtcp_t": 1_110_000, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 369-2015-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2016, "temporada": 1, "inicio": "2016-06-18", "fin": "2016-08-15",
     "lmtcp_t": None, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 228-2016-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2016, "temporada": 2, "inicio": "2016-11-01", "fin": "2017-01-27",
     "lmtcp_t": 2_000_000, "desembarque_oficial_t": None, "avance_cuota": 98.1,
     "resolucion": None, "fuente": "IMARPE (Evaluacion del POI al I Trim. 2017)"},
    {"anio": 2017, "temporada": 1, "inicio": "2017-04-22", "fin": "2017-07-31",
     "lmtcp_t": 2_800_000, "desembarque_oficial_t": None, "avance_cuota": 84.0,
     "resolucion": None, "fuente": "IMARPE (Evaluacion del POI)"},
    {"anio": 2017, "temporada": 2, "inicio": "2017-11-27", "fin": "2018-01-26",
     "lmtcp_t": 1_490_000, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 560-2017-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2018, "temporada": 2, "inicio": "2018-11-15", "fin": "2019-04-03",
     "lmtcp_t": 2_100_000, "desembarque_oficial_t": 2_059_000, "avance_cuota": 98.0,
     "resolucion": "R.M. 129-2019-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2019, "temporada": 1, "inicio": "2019-05-04", "fin": "2019-07-31",
     "lmtcp_t": 2_100_000, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 162-2019-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2019, "temporada": 2, "inicio": "2019-11-01", "fin": "2020-01-31",
     "lmtcp_t": 2_786_000, "desembarque_oficial_t": None, "avance_cuota": 35.92,
     "resolucion": "R.M. 483-2019-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2020, "temporada": 1, "inicio": "2020-05-13", "fin": "2020-08-15",
     "lmtcp_t": None, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 147-2020 / 263-2020-PRODUCE", "fuente": "PRODUCE / IMARPE"},
    {"anio": 2020, "temporada": 2, "inicio": "2020-11-12", "fin": "2021-01-31",
     "lmtcp_t": 2_780_000, "desembarque_oficial_t": 2_450_000, "avance_cuota": 88.2,
     "resolucion": "R.M. 383-2020-PRODUCE", "fuente": "PRODUCE (OGEIEE)"},
    {"anio": 2021, "temporada": 1, "inicio": "2021-04-23", "fin": "2021-08-12",
     "lmtcp_t": 2_509_000, "desembarque_oficial_t": None, "avance_cuota": 98.3,
     "resolucion": "R.M. 120-2021-PRODUCE", "fuente": "IMARPE (An. cien. 2021)"},
    {"anio": 2021, "temporada": 2, "inicio": "2021-11-15", "fin": "2021-12-30",
     "lmtcp_t": 2_047_000, "desembarque_oficial_t": None, "avance_cuota": 95.8,
     "resolucion": "R.M. 380-2021-PRODUCE", "fuente": "IMARPE (An. cien. 2021)"},
    {"anio": 2022, "temporada": 1, "inicio": "2022-05-04", "fin": "2022-07-17",
     "lmtcp_t": 2_792_000, "desembarque_oficial_t": 2_250_112, "avance_cuota": 80.59,
     "resolucion": "R.M. 167-2022 / 254-2022-PRODUCE", "fuente": "PRODUCE / IMARPE"},
    {"anio": 2022, "temporada": 2, "inicio": "2022-11-01", "fin": "2023-01-31",
     "lmtcp_t": 2_283_000, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 391-2022-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2023, "temporada": 1, "inicio": "2023-06-08", "fin": "2023-10-25",
     "lmtcp_t": 1_091_000, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 191-2023-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2023, "temporada": 2, "inicio": "2023-10-26", "fin": "2024-01-31",
     "lmtcp_t": 1_682_000, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 358-2023-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2024, "temporada": 1, "inicio": "2024-04-16", "fin": "2024-07-18",
     "lmtcp_t": 2_475_000, "desembarque_oficial_t": 2_430_589, "avance_cuota": 98.21,
     "resolucion": "R.M. 289-2024-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2024, "temporada": 2, "inicio": "2024-11-01", "fin": "2025-01-16",
     "lmtcp_t": 2_510_000, "desembarque_oficial_t": 2_310_422, "avance_cuota": 92.0,
     "resolucion": "R.M. 419-2024 / 017-2025-PRODUCE", "fuente": "PRODUCE / IMARPE"},
    {"anio": 2025, "temporada": 1, "inicio": "2025-04-22", "fin": "2025-07-31",
     "lmtcp_t": 3_000_000, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 148-2025-PRODUCE", "fuente": "PRODUCE"},
    {"anio": 2025, "temporada": 2, "inicio": "2025-11-07", "fin": "2026-02-01",
     "lmtcp_t": 1_630_000, "desembarque_oficial_t": 1_596_013, "avance_cuota": 97.91,
     "resolucion": "R.M. 368-2025 / 384-2025 / 022-2026-PRODUCE", "fuente": "PRODUCE / IMARPE"},
    {"anio": 2026, "temporada": 1, "inicio": "2026-04-09", "fin": "2026-08-20",
     "lmtcp_t": 1_914_049, "desembarque_oficial_t": None, "avance_cuota": None,
     "resolucion": "R.M. 085-2026-PRODUCE", "fuente": "PRODUCE / IMARPE"},
]

SERIES = {
    "precio_hamburgo": "PN01649XM",
    "precio_export_harina": "PN38766BM",
    "volumen_export_harina": "PN38765BM",
    "precio_export_aceite": "PN38769BM",
    "volumen_export_aceite": "PN38768BM",
    "valor_fob_harina": "PN43461BM",
    "anchoveta_industrial": "PN01848AM",
}

# Desembarque de anchoveta para harina y aceite por departamento (toneladas).
# Fuente: BCRP / Ministerio de la Producción. Permite desagregar captura por zona.
SERIES_CAPTURA_ZONAS = {
    "Piura": "RD12917DM",
    "La Libertad": "RD12921DM",
    "Ancash": "RD12924DM",
    "Lima": "RD12930DM",
    "Ica": "RD12938DM",
    "Arequipa": "RD12941DM",
    "Moquegua": "RD12948DM",
}

MESES = {
    "Ene": 1, "Feb": 2, "Mar": 3, "Abr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Ago": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dic": 12,
}

MESES_ESTACION = {
    "DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6,
    "JJA": 7, "JAS": 8, "ASO": 9, "SON": 10, "OND": 11, "NDJ": 12,
}


def parsear_periodo(nombre: str) -> pd.Timestamp:
    """Convierte un periodo de BCRPData (p. ej. 'Ene.2026') a fecha."""
    partes = nombre.split(".")
    mes_txt, anio_txt = partes[0][:3], partes[-1]
    anio = int(anio_txt)
    if anio < 100:
        anio += 2000
    return pd.Timestamp(year=anio, month=MESES[mes_txt], day=1)


def _a_numero(valor: str) -> float:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return float("nan")


def descargar_bcrp(codigos: str | list[str], inicio: str, fin: str,
                   timeout: int = 40) -> pd.DataFrame:
    """Descarga una o varias series de BCRPData en formato largo."""
    if isinstance(codigos, str):
        codigos = [codigos]
    url = f"{BCRP_API}/{'-'.join(codigos)}/json/{inicio}/{fin}"
    respuesta = requests.get(url, headers=HEADERS, timeout=timeout)
    respuesta.raise_for_status()
    data = respuesta.json()
    nombres = [serie["name"] for serie in data["config"]["series"]]
    filas = []
    for periodo in data["periods"]:
        fecha = parsear_periodo(periodo["name"])
        for codigo, nombre, valor in zip(codigos, nombres, periodo["values"]):
            filas.append({
                "codigo": codigo,
                "serie": nombre,
                "fecha": fecha,
                "valor": _a_numero(valor),
            })
    return pd.DataFrame(filas)


def cargar_precios(inicio: str, fin: str, db_path: Path | str = DB_PATH) -> int:
    """Carga precios de harina y aceite de pescado en la tabla precios."""
    codigos = [SERIES["precio_hamburgo"], SERIES["precio_export_harina"],
               SERIES["precio_export_aceite"]]
    catalogo = {
        SERIES["precio_hamburgo"]: ("harina", "BCRP - Hamburgo"),
        SERIES["precio_export_harina"]: ("harina", "BCRP - Export"),
        SERIES["precio_export_aceite"]: ("aceite", "BCRP - Export"),
    }
    datos = descargar_bcrp(codigos, inicio, fin)
    filas = []
    for _, fila in datos.iterrows():
        if pd.isna(fila["valor"]):
            continue
        producto, fuente = catalogo[fila["codigo"]]
        filas.append({
            "fecha": fila["fecha"],
            "producto": producto,
            "precio_usd_t": fila["valor"],
            "fuente": fuente,
        })
    return upsert_dataframe(pd.DataFrame(filas), "precios", db_path)


def cargar_captura(inicio: str, fin: str, db_path: Path | str = DB_PATH,
                   por_zona: bool = False) -> pd.DataFrame:
    """Carga la captura de anchoveta para consumo industrial (toneladas).

    Con ``por_zona=True`` descarga el desembarque por departamento (BCRP/MINPRODUCE,
    series RD12917DM-RD12948DM) para reflejar zonas de captura; de lo contrario usa
    la serie nacional agregada (PN01848AM).
    """
    if por_zona:
        return cargar_captura_por_zona(inicio, fin, db_path)
    datos = descargar_bcrp(SERIES["anchoveta_industrial"], inicio, fin).dropna(subset=["valor"])
    tabla = pd.DataFrame({
        "fecha": datos["fecha"],
        "recurso": "anchoveta",
        "zona": "nacional",
        "toneladas": datos["valor"] * 1000,
    })
    upsert_dataframe(tabla, "captura", db_path)
    return tabla


def cargar_captura_por_zona(inicio: str, fin: str, db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """Carga captura/desembarque de anchoveta por departamento (zona) desde BCRP.

    Usa las series de desembarque para harina y aceite por departamento (toneladas),
    fuente BCRP / Ministerio de la Producción. Cada departamento se registra como zona.
    """
    codigos = list(SERIES_CAPTURA_ZONAS.values())
    zonas_por_codigo = {v: k for k, v in SERIES_CAPTURA_ZONAS.items()}
    datos = descargar_bcrp(codigos, inicio, fin)
    if datos.empty:
        return pd.DataFrame(columns=["fecha", "recurso", "zona", "toneladas"])
    datos = datos.dropna(subset=["valor"]).copy()
    datos["zona"] = datos["codigo"].map(zonas_por_codigo)
    datos = datos.dropna(subset=["zona"])
    tabla = pd.DataFrame({
        "fecha": datos["fecha"],
        "recurso": "anchoveta",
        "zona": datos["zona"],
        "toneladas": datos["valor"].astype(float),
    })
    tabla = tabla.sort_values(["fecha", "zona"]).reset_index(drop=True)
    if not tabla.empty:
        upsert_dataframe(tabla, "captura", db_path)
    return tabla


def cargar_produccion(inicio: str, fin: str, db_path: Path | str = DB_PATH) -> int:
    """Estima la produccion de harina a partir de la anchoveta industrial.

    La produccion oficial de harina no tiene serie mensual de acceso directo;
    se estima con un rendimiento de conversion documentado.
    """
    datos = descargar_bcrp(SERIES["anchoveta_industrial"], inicio, fin).dropna(subset=["valor"])
    tabla = pd.DataFrame({
        "fecha": datos["fecha"],
        "producto": "harina",
        "toneladas": datos["valor"] * 1000 * RENDIMIENTO_HARINA,
    })
    return upsert_dataframe(tabla, "produccion", db_path)


def cargar_exportaciones(inicio: str, fin: str, db_path: Path | str = DB_PATH) -> int:
    """Carga volumen y valor FOB de exportacion de harina de pescado."""
    codigos = [SERIES["volumen_export_harina"], SERIES["valor_fob_harina"]]
    datos = descargar_bcrp(codigos, inicio, fin)
    pivote = datos.pivot_table(index="fecha", columns="codigo", values="valor")
    tabla = pd.DataFrame({
        "fecha": pivote.index,
        "producto": "harina",
        "pais_destino": "Total",
        "volumen_t": pivote[SERIES["volumen_export_harina"]] * 1000,
        "valor_usd": pivote[SERIES["valor_fob_harina"]] * 1e6,
    }).dropna().reset_index(drop=True)
    return upsert_dataframe(tabla, "exportaciones", db_path)


def parsear_oni(contenido: str) -> pd.DataFrame:
    """Convierte la tabla ONI de la NOAA (temporadas de 3 meses) en serie mensual.

    Cada estacion se asigna a su mes central (DJF -> enero) para poder unir la
    anomalia con las series mensuales de captura, produccion, precios y
    exportaciones.
    """
    datos = pd.read_csv(io.StringIO(contenido), sep=r"\s+")
    fechas = pd.to_datetime({
        "year": datos["YR"],
        "month": datos["SEAS"].map(MESES_ESTACION),
        "day": 1,
    })
    tabla = pd.DataFrame({"fecha": fechas, "oni": datos["ANOM"].astype(float)})
    return tabla.sort_values("fecha").drop_duplicates("fecha").reset_index(drop=True)


def descargar_oni(timeout: int = 30) -> pd.DataFrame:
    """Descarga el indice ONI (Oceanic Nino Index) del CPC de la NOAA."""
    respuesta = requests.get(ONI_URL, headers=HEADERS, timeout=timeout)
    respuesta.raise_for_status()
    return parsear_oni(respuesta.text)


def cargar_enso(inicio: str = "1950-01", fin: str = "2026-12",
                db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """Carga el indice ONI en la tabla ``enso`` y devuelve el rango pedido.

    Intenta descargar la serie actualizada del CPC de la NOAA y, si no hay
    conexion, usa la copia local ``data/oni_referencia.csv``.
    """
    try:
        datos = descargar_oni()
    except Exception:
        datos = pd.read_csv(ONI_REFERENCIA, parse_dates=["fecha"])
    datos["fecha"] = pd.to_datetime(datos["fecha"])
    datos = datos[(datos["fecha"] >= pd.Timestamp(inicio)) & (datos["fecha"] <= pd.Timestamp(fin))]
    datos = datos.dropna(subset=["oni"]).reset_index(drop=True)
    if not datos.empty:
        upsert_dataframe(datos, "enso", db_path)
    return datos


def cargar_temporadas_pesca(db_path: Path | str = DB_PATH) -> int:
    """Carga el calendario oficial de temporadas de pesca de anchoveta.

    Las ventanas provienen de las resoluciones ministeriales de PRODUCE que
    autorizan cada temporada; el LMTCP es el Limite Maximo Total de Captura
    Permisible de la Zona Norte-Centro.
    """
    tabla = pd.DataFrame(TEMPORADAS_PESCA)
    tabla["inicio"] = pd.to_datetime(tabla["inicio"]).dt.strftime("%Y-%m-%d")
    tabla["fin"] = pd.to_datetime(tabla["fin"]).dt.strftime("%Y-%m-%d")
    return upsert_dataframe(tabla, "temporadas_pesca", db_path)


def cargar_sunat_exportaciones(ruta_csv: Path | str, db_path: Path | str = DB_PATH) -> int:
    """Carga exportaciones con desglose por pais desde un CSV compatible.

    El archivo debe tener las columnas: fecha, producto, pais_destino,
    volumen_t y valor_usd. Puede ser un consolidado SUNAT oficial descargado
    localmente o la serie referencial incluida en
    ``data/csv/exportaciones_paises_top5_ref.csv``.
    """
    df = pd.read_csv(ruta_csv)
    esperadas = {"fecha", "producto", "pais_destino", "volumen_t", "valor_usd"}
    faltantes = esperadas - set(df.columns)
    if faltantes:
        raise ValueError(f"El CSV no tiene las columnas requeridas: {sorted(faltantes)}")
    return upsert_dataframe(df[list(esperadas)], "exportaciones", db_path)


def cargar_todo_bcrp(inicio: str = "2015-01", fin: str = "2026-07",
                     limpiar: bool = True, db_path: Path | str = DB_PATH,
                     captura_por_zona: bool = False) -> None:
    """Carga en un solo paso precios, captura, produccion, exportaciones y el ONI."""
    if limpiar:
        vaciar_tablas(("captura", "produccion", "precios", "exportaciones"), db_path)
    print("Descargando precios...")
    print(f"  precios: {cargar_precios(inicio, fin, db_path)} filas")
    print("Descargando captura...")
    captura = cargar_captura(inicio, fin, db_path, por_zona=captura_por_zona)
    etiqueta = "por zona/departamento" if captura_por_zona else "nacional"
    print(f"  captura ({etiqueta}): {len(captura)} filas")
    print("Estimando produccion...")
    print(f"  produccion: {cargar_produccion(inicio, fin, db_path)} filas")
    print("Descargando exportaciones...")
    print(f"  exportaciones: {cargar_exportaciones(inicio, fin, db_path)} filas")
    print("Descargando indice ENSO (ONI - NOAA)...")
    print(f"  enso: {len(cargar_enso(inicio, fin, db_path))} filas")
    print("Cargando calendario de temporadas de pesca (PRODUCE)...")
    print(f"  temporadas_pesca: {cargar_temporadas_pesca(db_path)} filas")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Carga de datos abiertos del proyecto")
    parser.add_argument("--desde", default="2015-01", help="periodo inicial (AAAA-MM)")
    parser.add_argument("--hasta", default="2026-07", help="periodo final (AAAA-MM)")
    parser.add_argument("--sunat", default=None,
                        help="ruta a CSV de exportaciones por pais (SUNAT/desagregado); reemplaza exportaciones")
    parser.add_argument("--exportaciones-csv", default=None, dest="exportaciones_csv",
                        help="ruta a CSV de exportaciones por pais; reemplaza exportaciones")
    parser.add_argument("--paises-ref", action="store_true", dest="paises_ref",
                        help="carga la serie referencial Top 5 paises (data/csv/exportaciones_paises_top5_ref.csv)")
    parser.add_argument("--captura-zonas", action="store_true", dest="captura_zonas",
                        help="en la carga completa, descarga captura por departamento/zona (BCRP)")
    parser.add_argument("--solo-captura-zonas", action="store_true", dest="solo_captura_zonas",
                        help="actualiza solo la tabla captura con desembarque por departamento/zona (BCRP)")
    parser.add_argument("--sin-limpiar", action="store_true",
                        help="no borra las tablas antes de cargar")
    argumentos = parser.parse_args()

    if argumentos.solo_captura_zonas:
        vaciar_tablas(("captura",), db_path=DB_PATH)
        captura = cargar_captura_por_zona(argumentos.desde, argumentos.hasta, db_path=DB_PATH)
        zonas = sorted(captura["zona"].dropna().unique().tolist()) if not captura.empty else []
        print(f"  captura (por zona/departamento): {len(captura)} filas; zonas: {', '.join(zonas) if zonas else '-'}")
    else:
        cargar_todo_bcrp(argumentos.desde, argumentos.hasta, limpiar=not argumentos.sin_limpiar,
                         captura_por_zona=argumentos.captura_zonas)
        ruta_exp = argumentos.exportaciones_csv or argumentos.sunat
        if argumentos.paises_ref:
            ruta_exp = DATA_DIR / "csv" / "exportaciones_paises_top5_ref.csv"
        if ruta_exp:
            vaciar_tablas(("exportaciones",), db_path=DB_PATH)
            print(f"  exportaciones (por pais): {cargar_sunat_exportaciones(ruta_exp, db_path=DB_PATH)} filas")
    print("Carga de datos abiertos finalizada.")
