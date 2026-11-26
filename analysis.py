"""Analisis exploratorio y modelos de regresion lineal del proyecto.

Carga las tablas del repositorio SQLite, calcula indicadores descriptivos,
la correlacion entre captura, exportaciones y precios, el efecto del
Fenomeno del Nino (indice ONI) sobre el sector, y entrena los modelos de
regresion lineal del proyecto.
"""

from __future__ import annotations

import copy as _copy
from functools import wraps as _wraps
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import linregress, pearsonr, spearmanr
from scipy.stats import t as distribucion_t
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

from database import DB_PATH, read_table

# Ventana estandar de las temporadas de pesca de anchoveta (Zona Norte-Centro).
# El D.S. 021-2008-PRODUCE fija dos temporadas por ano calendario: la primera
# coincide con el ciclo reproductivo de primavera-verano y la segunda con el
# desove de verano. Cuando no hay resolucion documentada se usa esta ventana.
VENTANA_ESTANDAR = {
    1: ((4, 1), (7, 31)),
    2: ((11, 1), (1, 31)),
}


def cargar_datos(db_path: Path | str = DB_PATH) -> dict[str, pd.DataFrame]:
    """Carga las tablas del repositorio en un diccionario de DataFrames."""
    datos = {
        "captura": read_table("captura", db_path),
        "produccion": read_table("produccion", db_path),
        "precios": read_table("precios", db_path),
        "exportaciones": read_table("exportaciones", db_path),
        "enso": read_table("enso", db_path),
        "temporadas_pesca": read_table("temporadas_pesca", db_path),
        "noticias": read_table("noticias", db_path),
    }
    if datos["enso"].empty:
        try:
            from loaders import cargar_enso
            cargar_enso(db_path=db_path)
            datos["enso"] = read_table("enso", db_path)
        except Exception:
            pass
    return datos


def kpis(df_produccion: pd.DataFrame, df_precios: pd.DataFrame,
         df_exportaciones: pd.DataFrame) -> dict:
    """Calcula los indicadores clave y su variacion interanual."""
    prod = df_produccion.groupby("fecha")["toneladas"].sum().sort_index()

    precios = df_precios
    if not precios.empty and "producto" in precios.columns and (precios["producto"] == "harina").any():
        precios = precios[precios["producto"] == "harina"]
    if not precios.empty and "fuente" in precios.columns and (precios["fuente"] == "BCRP - Export").any():
        precios = precios[precios["fuente"] == "BCRP - Export"]
    precio = precios.groupby("fecha")["precio_usd_t"].mean().sort_index()

    valor = df_exportaciones.groupby("fecha")["valor_usd"].sum().sort_index()

    def var(serie: pd.Series) -> float | None:
        if len(serie) < 13:
            return None
        actual, anterior = serie.iloc[-1], serie.iloc[-13]
        return float((actual - anterior) / anterior * 100) if anterior else None

    return {
        "produccion_ultima": float(prod.iloc[-1]) if len(prod) else 0.0,
        "precio_ultimo": float(precio.iloc[-1]) if len(precio) else 0.0,
        "exportacion_ultima": float(valor.iloc[-1]) if len(valor) else 0.0,
        "var_produccion": var(prod),
        "var_precio": var(precio),
        "var_exportacion": var(valor),
    }


def variacion_interanual(df: pd.DataFrame, columna_valor: str,
                         grupo: str = "producto") -> pd.DataFrame:
    """Agrega la serie mensual y calcula la variacion porcentual interanual."""
    serie = df.groupby(["fecha", grupo])[columna_valor].sum().reset_index()
    serie = serie.sort_values(["fecha", grupo])
    serie["anio"] = serie["fecha"].dt.year
    serie["mes"] = serie["fecha"].dt.month
    serie["var_interanual"] = (
        serie.groupby([grupo, "mes"])[columna_valor].pct_change() * 100
    )
    return serie


def serie_consolidada(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Une las series mensuales de captura, produccion, exportacion y precio."""
    captura = datos["captura"].groupby("fecha")["toneladas"].sum().rename("captura_t")
    produccion = datos["produccion"].groupby("fecha")["toneladas"].sum().rename("produccion_t")
    exportado = datos["exportaciones"].groupby("fecha")["volumen_t"].sum().rename("exportado_t")
    valor = datos["exportaciones"].groupby("fecha")["valor_usd"].sum().rename("valor_usd")

    precios = datos["precios"]
    if "producto" in precios.columns and (precios["producto"] == "harina").any():
        precios = precios[precios["producto"] == "harina"]
    if "fuente" in precios.columns and (precios["fuente"] == "BCRP - Export").any():
        precios = precios[precios["fuente"] == "BCRP - Export"]
    precio = precios.groupby("fecha")["precio_usd_t"].mean().rename("precio_usd_t")

    return pd.concat([captura, produccion, exportado, valor, precio],
                     axis=1).sort_index()


def matriz_correlacion(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Correlacion contemporanea entre las series consolidadas."""
    return serie_consolidada(datos).corr(numeric_only=True)


def correlacion_rezagada(datos: dict[str, pd.DataFrame], variable: str = "captura_t",
                         objetivo: str = "exportado_t", max_rezago: int = 12,
                         min_observaciones: int = 8) -> pd.DataFrame:
    """Correlacion entre dos series para cada rezago de la variable.

    Un rezago positivo significa que la variable se adelanta al objetivo:
    rezago = 2 compara la captura de hace 2 meses con la exportacion actual.
    Solo se devuelven los rezagos con al menos ``min_observaciones`` pares
    validos, para evitar correlaciones espurias con pocos datos.
    """
    serie = serie_consolidada(datos)
    filas = []
    for rezago in range(-max_rezago, max_rezago + 1):
        par = pd.concat([serie[variable].shift(rezago), serie[objetivo]], axis=1).dropna()
        if len(par) < min_observaciones:
            continue
        correlacion = par.iloc[:, 0].corr(par.iloc[:, 1])
        filas.append({"rezago": rezago, "correlacion": correlacion, "n": len(par)})
    return pd.DataFrame(filas, columns=["rezago", "correlacion", "n"])


def mejor_rezago(datos: dict[str, pd.DataFrame], variable: str = "captura_t",
                 objetivo: str = "exportado_t", max_rezago: int = 12,
                 min_observaciones: int = 8) -> dict | None:
    """Devuelve el rezago con mayor correlacion absoluta, o None si no hay datos."""
    tabla = correlacion_rezagada(datos, variable, objetivo, max_rezago, min_observaciones)
    if tabla.empty:
        return None
    fila = tabla.loc[tabla["correlacion"].abs().idxmax()]
    return {"rezago": int(fila["rezago"]), "correlacion": float(fila["correlacion"]),
            "n": int(fila["n"])}


def recortar_datos(datos: dict[str, pd.DataFrame], inicio: str | pd.Timestamp,
                   fin: str | pd.Timestamp) -> dict[str, pd.DataFrame]:
    """Filtra todas las tablas con columna ``fecha`` al periodo indicado."""
    inicio, fin = pd.Timestamp(inicio), pd.Timestamp(fin)
    recortados = {}
    for nombre, tabla in datos.items():
        if isinstance(tabla, pd.DataFrame) and "fecha" in tabla.columns:
            recortados[nombre] = tabla[tabla["fecha"].between(inicio, fin)].copy()
        else:
            recortados[nombre] = tabla
    return recortados


def correlaciones_captura(datos: dict[str, pd.DataFrame], max_rezago: int = 12,
                          min_observaciones: int = 12) -> pd.DataFrame:
    """Relaciona la captura de anchoveta con produccion, precio y exportacion.

    Para cada variable devuelve la correlacion contemporanea y el mejor rezago
    de la captura (cuantos meses antes explica mejor a la otra variable).
    """
    serie = serie_consolidada(datos)
    objetivos = {
        "produccion_t": "Producción (t)",
        "precio_usd_t": "Precio (USD/t)",
        "exportado_t": "Exportación (t)",
    }
    filas = []
    for columna, etiqueta in objetivos.items():
        par = serie[["captura_t", columna]].dropna()
        if len(par) < 3:
            continue
        mejor = mejor_rezago(datos, variable="captura_t", objetivo=columna,
                             max_rezago=max_rezago, min_observaciones=min_observaciones)
        filas.append({
            "variable": etiqueta,
            "r_contemporanea": float(par["captura_t"].corr(par[columna])),
            "mejor_rezago": int(mejor["rezago"]) if mejor else None,
            "r_mejor": float(mejor["correlacion"]) if mejor else None,
            "n": int(mejor["n"]) if mejor else int(len(par)),
        })
    return pd.DataFrame(filas)


UMBRAL_ENSO = 0.5

VARIABLES_ENSO = {
    "captura_t": "Captura (t)",
    "produccion_t": "Producción (t)",
    "exportado_t": "Exportación (t)",
    "precio_usd_t": "Precio (USD/t)",
}


def clasificar_fase(oni: float | None) -> str:
    """Clasifica un valor del ONI en la fase del fenomeno El Nino / La Nina.

    Se usa el umbral ±0.5 °C del Oceanic Nino Index: valores iguales o
    superiores a ese umbral en cualquier direccion definen un evento.
    """
    if oni is None or pd.isna(oni):
        return "sin dato"
    if oni >= UMBRAL_ENSO:
        return "El Niño"
    if oni <= -UMBRAL_ENSO:
        return "La Niña"
    return "Neutral"


def serie_enso(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Une la serie consolidada del sector con el indice ONI y su fase.

    Permite estudiar el efecto del Fenomeno del Nino sobre la captura, la
    produccion, las exportaciones y el precio de la harina de pescado.
    """
    serie = serie_consolidada(datos)
    enso = datos.get("enso")
    if enso is None or enso.empty:
        serie["oni"] = np.nan
        serie["fase"] = "sin dato"
        return serie
    enso = enso[["fecha", "oni"]].drop_duplicates("fecha").set_index("fecha")
    serie = serie.join(enso, how="left")
    serie["fase"] = [clasificar_fase(v) for v in serie["oni"]]
    return serie


def comparacion_fases(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Compara el nivel de cada variable del sector segun la fase ENSO.

    Para no mezclar el efecto del ciclo estacional de pesca con el del mar, la
    variacion se calcula sobre la serie desestacionalizada: cada mes se divide
    entre su promedio historico de ese mismo mes calendario y luego se promedia
    por fase. Asi ``var_vs_neutral`` mide cuanto se aparta cada fase de su
    patron estacional habitual.
    """
    serie = serie_enso(datos)
    serie = serie[serie["fase"].isin(["El Niño", "La Niña", "Neutral"])]
    filas = []
    for columna, etiqueta in VARIABLES_ENSO.items():
        climatologia = serie.groupby(serie.index.month)[columna].transform("mean")
        indice_estacional = serie[columna] / climatologia
        base = indice_estacional[serie["fase"] == "Neutral"].mean()
        for fase in ("El Niño", "Neutral", "La Niña"):
            valores = serie.loc[serie["fase"] == fase, columna].dropna()
            indice = indice_estacional[serie["fase"] == fase].dropna()
            if valores.empty or indice.empty:
                continue
            variacion = ((indice.mean() - base) / base * 100
                         if base and not np.isnan(base) else np.nan)
            filas.append({
                "fase": fase,
                "variable": etiqueta,
                "meses": int(len(valores)),
                "promedio": float(valores.mean()),
                "var_vs_neutral": float(variacion) if not np.isnan(variacion) else np.nan,
            })
    return pd.DataFrame(filas)


def serie_anual_enso(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Resume la serie ENSO por anio: totales del sector y ONI promedio.

    La agregacion anual elimina el ruido estacional mensual y deja ver la
    relacion de fondo entre el calentamiento del mar y el sector. Se anaden
    el maximo estacional del ONI (``oni_max``), los ingresos por exportacion
    y el numero de meses observados en cada anio.
    """
    serie = serie_enso(datos).dropna(subset=["oni"])
    if serie.empty:
        return serie
    agregaciones = {
        "captura_t": ("captura_t", "sum"),
        "produccion_t": ("produccion_t", "sum"),
        "exportado_t": ("exportado_t", "sum"),
        "precio_usd_t": ("precio_usd_t", "mean"),
        "oni": ("oni", "mean"),
        "oni_max": ("oni", "max"),
        "meses": ("oni", "count"),
    }
    if "valor_usd" in serie.columns:
        agregaciones["valor_usd"] = ("valor_usd", "sum")
    return serie.assign(anio=serie.index.year).groupby("anio").agg(**agregaciones)


def calendario_temporadas(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Construye el calendario de temporadas de pesca de anchoveta por anio.

    Usa la ventanas oficiales de PRODUCE (tabla ``temporadas_pesca``) y
    completa las temporadas sin resolucion documentada con la ventana
    estandar de la norma, marcadas con ``fuente = "estandar"``. La segunda
    temporada de un anio se cierra en enero del anio siguiente.
    """
    oficial = datos.get("temporadas_pesca")
    if oficial is None or oficial.empty:
        oficial = pd.DataFrame(columns=["anio", "temporada", "inicio", "fin",
                                        "lmtcp_t", "desembarque_oficial_t",
                                        "avance_cuota", "resolucion", "fuente"])

    capt = datos.get("captura")
    if capt is not None and not capt.empty:
        anios = range(int(capt["fecha"].dt.year.min()),
                      int(capt["fecha"].dt.year.max()) + 1)
    else:
        anios = range(2015, 2027)

    filas = []
    for anio in anios:
        for temporada in (1, 2):
            documentada = oficial[(oficial["anio"] == anio)
                                  & (oficial["temporada"] == temporada)]
            if not documentada.empty:
                fila = documentada.iloc[0]
                filas.append({
                    "anio": anio,
                    "temporada": temporada,
                    "etiqueta": f"Temporada {temporada} {anio}",
                    "inicio": pd.Timestamp(fila["inicio"]),
                    "fin": pd.Timestamp(fila["fin"]),
                    "lmtcp_t": fila.get("lmtcp_t"),
                    "desembarque_oficial_t": fila.get("desembarque_oficial_t"),
                    "avance_cuota": fila.get("avance_cuota"),
                    "resolucion": fila.get("resolucion"),
                    "fuente": fila.get("fuente"),
                    "oficial": True,
                })
                continue
            (mes_inicio, dia_inicio), (mes_fin, dia_fin) = VENTANA_ESTANDAR[temporada]
            inicio = pd.Timestamp(year=anio, month=mes_inicio, day=dia_inicio)
            fin = pd.Timestamp(year=anio + (1 if mes_fin < mes_inicio else 0),
                               month=mes_fin, day=dia_fin)
            filas.append({
                "anio": anio,
                "temporada": temporada,
                "etiqueta": f"Temporada {temporada} {anio}",
                "inicio": inicio,
                "fin": fin,
                "lmtcp_t": None,
                "desembarque_oficial_t": None,
                "avance_cuota": None,
                "resolucion": None,
                "fuente": "estandar",
                "oficial": False,
            })
    calendario = pd.DataFrame(filas)
    calendario["meses"] = [len(pd.period_range(inicio, fin, freq="M"))
                           for inicio, fin in zip(calendario["inicio"], calendario["fin"])]
    return calendario


def serie_temporadas(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza cada temporada de pesca con el ONI y el desembarque de anchoveta.

    Por temporada devuelve el ONI medio y maximo registrado durante la ventana
    de pesca, el desembarque acumulado en esa ventana, su peso dentro del ano
    y el avance de la cuota (LMTCP) cuando PRODUCE la documento. La columna
    ``completa`` indica si la serie de landings cubre toda la ventana: las
    temporadas todavia en curso (como la primera de 2026) no son comparables.
    """
    serie = serie_enso(datos)
    calendario = calendario_temporadas(datos)
    if serie.empty or calendario.empty:
        return pd.DataFrame()

    filas = []
    for _, temporada in calendario.iterrows():
        # La serie es mensual: se incluyen todos los meses calendario que
        # solapan la ventana (los extremos parciales se asignan al mes entero).
        inicio_mes = temporada["inicio"].to_period("M").to_timestamp()
        fin_mes = temporada["fin"].to_period("M").to_timestamp()
        ventana = serie.loc[inicio_mes:fin_mes]
        if ventana.empty:
            continue
        oni = ventana["oni"].dropna()
        desembarque = float(ventana["captura_t"].sum())
        filas.append({
            "anio": int(temporada["anio"]),
            "temporada": int(temporada["temporada"]),
            "etiqueta": temporada["etiqueta"],
            "inicio": temporada["inicio"],
            "fin": temporada["fin"],
            "meses": int(temporada["meses"]),
            "desembarque_t": desembarque,
            "oni_medio": float(oni.mean()) if not oni.empty else np.nan,
            "oni_max": float(oni.max()) if not oni.empty else np.nan,
            "lmtcp_t": temporada["lmtcp_t"],
            "avance_cuota": temporada["avance_cuota"],
            "resolucion": temporada["resolucion"],
            "fuente": temporada["fuente"],
            "oficial": bool(temporada["oficial"]),
            "completa": bool(len(ventana) == temporada["meses"]),
        })
    tabla = pd.DataFrame(filas)
    anual = tabla.groupby("anio")["desembarque_t"].transform("sum")
    tabla["pct_del_ano"] = tabla["desembarque_t"] / anual * 100
    return tabla


def comparativo_anual_enso(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Comparativo anual entre el Fenomeno del Nino y el desembarque.

    Para cada anio reúne el ONI medio, el maximo estacional del ONI (y el mes
    en que se alcanza), el desembarque anual de anchoveta y su variacion
    interanual. ``completo`` marca los anios con cobertura anual total, lo que
    permite excluir del ajuste los anios parciales como 2026.
    """
    serie = serie_enso(datos)
    if serie.empty:
        return pd.DataFrame()
    anual = serie_anual_enso(datos)
    if anual.empty:
        return anual

    filas = []
    for anio, grupo in serie.groupby(serie.index.year):
        if anio not in anual.index:
            continue
        oni = grupo["oni"].dropna()
        if oni.empty:
            continue
        pico = oni.idxmax()
        meses_cubiertos = len(grupo)
        filas.append({
            "anio": int(anio),
            "oni": float(anual.loc[anio, "oni"]),
            "oni_max": float(oni.max()),
            "mes_pico": pico.strftime("%Y-%m"),
            "mes_pico_nombre": pico.strftime("%b %Y"),
            "captura_t": float(grupo["captura_t"].sum()),
            "meses_cubiertos": int(meses_cubiertos),
            "completo": bool(meses_cubiertos >= 12),
        })
    tabla = pd.DataFrame(filas).set_index("anio").sort_index()
    if not tabla.empty:
        tabla["var_interanual"] = tabla["captura_t"].pct_change() * 100
        tabla["captura_millones"] = tabla["captura_t"] / 1e6
    return tabla


def desembarque_periodo_equivalente(datos: dict[str, pd.DataFrame],
                                    meses: list[int]) -> pd.DataFrame:
    """Desembarque y ONI calculados sobre la misma ventana de meses en cada anio.

    Permite comparar periodos equivalentes: por ejemplo, ``meses=[1..7]`` deja
    a 2026 en las mismas condiciones que a los anos completos, en lugar de
    contrastar un ano truncado contra doce meses completos.
    """
    serie = serie_enso(datos)
    if serie.empty:
        return pd.DataFrame()
    filas = []
    for anio, grupo in serie.groupby(serie.index.year):
        seleccion = grupo[grupo.index.month.isin(meses)]
        if len(seleccion) != len(meses):
            continue
        oni = seleccion["oni"].dropna()
        fila = {
            "anio": int(anio),
            "desembarque_t": float(seleccion["captura_t"].sum()),
            "oni": float(oni.mean()) if not oni.empty else np.nan,
            "oni_max": float(oni.max()) if not oni.empty else np.nan,
            "meses": len(meses),
        }
        if "valor_usd" in seleccion.columns:
            fila["valor_usd"] = float(seleccion["valor_usd"].sum())
        if "exportado_t" in seleccion.columns:
            fila["exportado_t"] = float(seleccion["exportado_t"].sum())
        if "produccion_t" in seleccion.columns:
            fila["produccion_t"] = float(seleccion["produccion_t"].sum())
        if "precio_usd_t" in seleccion.columns:
            fila["precio_usd_t"] = float(seleccion["precio_usd_t"].mean())
        filas.append(fila)
    return pd.DataFrame(filas).set_index("anio").sort_index()


PERIODO_PANDEMIA = (2020, 2021)
"""Anios del periodoPandemia usado en los contrastes de COVID-19."""


def analisis_pandemia(datos: dict[str, pd.DataFrame]) -> dict:
    """Contrasta el ano 2020 con la tendencia estacional previa y posterior.

    Separa dos canales que pueden confundirse en 2020: el efecto oceanografico
    (ONI calido que retrasó la apertura de la primera temporada) y el efecto
    de la pandemia (caida de la demanda global y de la logistica). Para ello
    compara el primer y el segundo semestre de 2020 contra una base
    pre-pandemia (2015-2019) y otra post-pandemia (2021-2024), y sigue el
    precio de la harina y el volumen exportado, que son las variables donde el
    canal de la demanda si puede observarse.

    Devuelve un diccionario con las tablas y cifras usadas en el dashboard.
    """
    serie = serie_enso(datos)
    if serie.empty:
        return {}

    # --- 1) Semestres: 2020 contra la base previa y la posterior ---
    semestres = []
    for etiqueta, meses in (("Ene-Jun", range(1, 7)), ("Jul-Dic", range(7, 13))):
        for anio, grupo in serie.groupby(serie.index.year):
            seleccion = grupo[grupo.index.month.isin(meses)]
            if len(seleccion) != len(meses):
                continue
            semestres.append({
                "anio": int(anio),
                "semestre": etiqueta,
                "desembarque_t": float(seleccion["captura_t"].sum()),
                "produccion_t": float(seleccion["produccion_t"].sum())
                if "produccion_t" in seleccion.columns else np.nan,
                "exportado_t": float(seleccion["exportado_t"].sum())
                if "exportado_t" in seleccion.columns else np.nan,
                "valor_usd": float(seleccion["valor_usd"].sum())
                if "valor_usd" in seleccion.columns else np.nan,
                "precio_prom": float(seleccion["precio_usd_t"].mean())
                if "precio_usd_t" in seleccion.columns else np.nan,
                "oni": float(seleccion["oni"].mean()),
            })
    tabla_sem = pd.DataFrame(semestres)
    if tabla_sem.empty:
        return {}
    tabla_sem["tasa_exportacion"] = np.where(
        tabla_sem["desembarque_t"] > 0,
        tabla_sem["exportado_t"] / tabla_sem["desembarque_t"] * 100,
        np.nan)

    base_pre = list(range(2015, 2020))
    base_post = list(range(2021, 2025))
    filas_base = []
    for etiqueta, meses in (("Ene-Jun", range(1, 7)), ("Jul-Dic", range(7, 13))):
        pre = tabla_sem[(tabla_sem["semestre"] == etiqueta)
                         & tabla_sem["anio"].isin(base_pre)]
        post = tabla_sem[(tabla_sem["semestre"] == etiqueta)
                          & tabla_sem["anio"].isin(base_post)]
        pandemic = tabla_sem[(tabla_sem["semestre"] == etiqueta)
                             & (tabla_sem["anio"] == 2020)]
        if pre.empty or pandemic.empty:
            continue
        ref_pre = float(pre["desembarque_t"].mean())
        ref_post = float(post["desembarque_t"].mean()) if not post.empty else np.nan
        filas_base.append({
            "semestre": etiqueta,
            "base_pre": ref_pre,
            "base_post": ref_post,
            "anio_2020": float(pandemic["desembarque_t"].iloc[0]),
            "desvio_pre_pct": (float(pandemic["desembarque_t"].iloc[0]) / ref_pre - 1) * 100
            if ref_pre else np.nan,
            "desvio_post_pct": (float(pandemic["desembarque_t"].iloc[0]) / ref_post - 1) * 100
            if ref_post and np.isfinite(ref_post) else np.nan,
            "precio_2020": float(pandemic["precio_prom"].iloc[0])
            if np.isfinite(pandemic["precio_prom"].iloc[0]) else np.nan,
            "precio_pre": float(pre["precio_prom"].mean())
            if np.isfinite(pre["precio_prom"].mean()) else np.nan,
            "exportado_2020": float(pandemic["exportado_t"].iloc[0])
            if np.isfinite(pandemic["exportado_t"].iloc[0]) else np.nan,
            "exportado_pre": float(pre["exportado_t"].mean())
            if np.isfinite(pre["exportado_t"].mean()) else np.nan,
        })
    tabla_base = pd.DataFrame(filas_base)

    # --- 2) Apertura de la primera temporada: cuando se permitio pescar ---
    calendario = calendario_temporadas(datos)
    aperturas = []
    if not calendario.empty:
        t1 = calendario[calendario["temporada"] == 1].copy()
        for _, fila in t1.iterrows():
            aperturas.append({
                "anio": int(fila["anio"]),
                "inicio": fila["inicio"],
                "mes_inicio": int(fila["inicio"].month),
                "dia_inicio": int(fila["inicio"].day),
                "oficial": bool(fila["oficial"]),
            })
    tabla_apertura = pd.DataFrame(aperturas).sort_values("anio") if aperturas \
        else pd.DataFrame()

    # --- 3) Precio y valor exportado anual: donde si se ve la demanda ---
    anual = []
    for anio, grupo in serie.groupby(serie.index.year):
        if len(grupo) < 12:
            continue
        anual.append({
            "anio": int(anio),
            "captura_t": float(grupo["captura_t"].sum()),
            "exportado_t": float(grupo["exportado_t"].sum()),
            "valor_usd": float(grupo["valor_usd"].sum()),
            "precio_prom": float(grupo["precio_usd_t"].mean()),
            "precio_min": float(grupo["precio_usd_t"].min()),
            "precio_max": float(grupo["precio_usd_t"].max()),
            "oni": float(grupo["oni"].mean()),
        })
    tabla_anual = pd.DataFrame(anual).set_index("anio").sort_index()

    # --- 4) Comparacion de precios por semestre con la base pre-pandemia ---
    precios = []
    for etiqueta, meses in (("Ene-Jun", range(1, 7)), ("Jul-Dic", range(7, 13))):
        bloque = tabla_sem[tabla_sem["semestre"] == etiqueta]
        pre = bloque[bloque["anio"].isin(base_pre)]
        pand = bloque[bloque["anio"] == 2020]
        if pre.empty or pand.empty:
            continue
        precios.append({
            "semestre": etiqueta,
            "precio_pre_prom": float(pre["precio_prom"].mean()),
            "precio_2020": float(pand["precio_prom"].iloc[0]),
            "desvio_precio_pct": (float(pand["precio_prom"].iloc[0])
                                  / float(pre["precio_prom"].mean()) - 1) * 100,
            "exportado_pre_prom": float(pre["exportado_t"].mean()),
            "exportado_2020": float(pand["exportado_t"].iloc[0]),
            "desvio_exportado_pct": (float(pand["exportado_t"].iloc[0])
                                     / float(pre["exportado_t"].mean()) - 1) * 100,
            "valor_pre_prom": float(pre["valor_usd"].mean()),
            "valor_2020": float(pand["valor_usd"].iloc[0]),
            "desvio_valor_pct": (float(pand["valor_usd"].iloc[0])
                                 / float(pre["valor_usd"].mean()) - 1) * 100,
            "tasa_pre_prom": float(pre["tasa_exportacion"].mean()),
            "tasa_2020": float(pand["tasa_exportacion"].iloc[0]),
            "desvio_tasa_pct": (float(pand["tasa_exportacion"].iloc[0])
                                / float(pre["tasa_exportacion"].mean()) - 1) * 100,
        })
    tabla_precios = pd.DataFrame(precios)

    return {
        "semestres": tabla_sem,
        "base": tabla_base,
        "apertura": tabla_apertura,
        "anual": tabla_anual,
        "precios": tabla_precios,
        "meses_pandemia": PERIODO_PANDEMIA,
    }


def test_oni_desembarque(serie: pd.DataFrame, x: str = "oni", y: str = "captura_t") -> dict:
    """Test estadistico de la relacion lineal entre el ONI y el desembarque.

    Devuelve la correlacion de Pearson (con su p-valor y el intervalo de
    confianza de la pendiente), la correlacion de Spearman (adecuada para
    muestras pequeñas y no paramétrica) y el ajuste de minimos cuadrados.
    """
    par = serie[[x, y]].dropna() if x in serie.columns and y in serie.columns \
        else pd.DataFrame()
    if len(par) < 3:
        return {"n": int(len(par)), "r": np.nan, "p_valor": np.nan,
                "r_spearman": np.nan, "p_spearman": np.nan, "pendiente": np.nan,
                "intercepto": np.nan, "r2": np.nan, "ic_pendiente": (np.nan, np.nan),
                "significativo": False}
    r, p_valor = pearsonr(par[x], par[y])
    rho, p_spearman = spearmanr(par[x], par[y])
    ajuste = linregress(par[x], par[y])
    if np.isfinite(ajuste.stderr) and ajuste.stderr > 0:
        critico = distribucion_t.ppf(0.975, len(par) - 2)
        ic_pendiente = (float(ajuste.slope - critico * ajuste.stderr),
                        float(ajuste.slope + critico * ajuste.stderr))
    else:
        ic_pendiente = (np.nan, np.nan)
    return {
        "n": int(len(par)),
        "r": float(r),
        "p_valor": float(p_valor),
        "r_spearman": float(rho),
        "p_spearman": float(p_spearman),
        "pendiente": float(ajuste.slope),
        "intercepto": float(ajuste.intercept),
        "r2": float(r ** 2),
        "ic_pendiente": ic_pendiente,
        "significativo": bool(p_valor < 0.05),
    }


def correlacion_oni_desembarque_rezagada(datos: dict[str, pd.DataFrame],
                                          max_rezago: int = 12,
                                          min_observaciones: int = 12) -> pd.DataFrame:
    """Correlacion mensual entre el ONI y el desembarque para cada rezago.

    Un rezago positivo compara el ONI de hace ``rezago`` meses con el
    desembarque actual; un rezago negativo anticipa el efecto oceanografico.
    """
    serie = serie_enso(datos)
    if serie["oni"].notna().sum() == 0:
        return pd.DataFrame(columns=["rezago", "correlacion", "p_valor", "n"])
    filas = []
    for rezago in range(-max_rezago, max_rezago + 1):
        par = pd.concat([serie["oni"].shift(rezago), serie["captura_t"]], axis=1).dropna()
        if len(par) < min_observaciones:
            continue
        r, p_valor = pearsonr(par.iloc[:, 0], par.iloc[:, 1])
        filas.append({"rezago": rezago, "correlacion": float(r),
                      "p_valor": float(p_valor), "n": int(len(par))})
    return pd.DataFrame(filas)


def correlaciones_anuales_enso(datos: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Correlacion anual entre el ONI medio y cada variable del sector."""
    anual = serie_anual_enso(datos)
    filas = []
    for columna, etiqueta in VARIABLES_ENSO.items():
        par = anual[[columna, "oni"]].dropna()
        if len(par) < 3:
            continue
        filas.append({
            "variable": etiqueta,
            "correlacion": float(par[columna].corr(par["oni"])),
            "n": int(len(par)),
        })
    return pd.DataFrame(filas)


def regresion_anual_enso(datos: dict[str, pd.DataFrame], variable: str = "captura_t") -> dict:
    """Modelo anual de una variable del sector en funcion del ONI promedio.

    El coeficiente indica cuantas unidades cambia la variable por cada grado
    de calentamiento (ONI) del anio.
    """
    anual = serie_anual_enso(datos)
    tabla = anual[[variable, "oni"]].dropna()
    modelo = entrenar_regresion(tabla[["oni"]], tabla[variable], min_muestras=6)
    modelo["variable"] = variable
    return modelo


def ajuste_anual_enso(datos: dict[str, pd.DataFrame], variable: str = "captura_t") -> dict:
    """Ajuste lineal anual entre el ONI y una variable del sector.

    A diferencia de ``regresion_anual_enso`` (que separa entrenamiento y
    prueba), este ajuste usa todos los años y sirve para describir la
    asociacion: pendiente, correlacion y varianza explicada (R²).
    """
    anual = serie_anual_enso(datos)
    par = anual[[variable, "oni"]].dropna()
    if len(par) < 3:
        raise ValueError("Se requieren al menos 3 años con datos de ONI y de la variable.")
    pendiente, intercepto = np.polyfit(par["oni"], par[variable], 1)
    r = float(par[variable].corr(par["oni"]))
    return {"pendiente": float(pendiente), "intercepto": float(intercepto),
            "r": r, "r2": r ** 2, "n": int(len(par))}


def correlacion_enso(datos: dict[str, pd.DataFrame], max_rezago: int = 12,
                     min_observaciones: int = 12) -> pd.DataFrame:
    """Correlacion mensual entre el ONI y cada variable para cada rezago.

    Un rezago positivo compara el ONI de hace ``rezago`` meses con la variable
    actual; si la mejor correlacion aparece con rezago negativo, el ONI de
    meses posteriores se asocia a la variable, indicio de que el impacto
    oceanografico tarda en trasladarse al sector.
    """
    serie = serie_enso(datos)
    if serie["oni"].notna().sum() == 0:
        return pd.DataFrame(columns=["variable", "rezago", "correlacion", "n"])
    filas = []
    for columna, etiqueta in VARIABLES_ENSO.items():
        for rezago in range(-max_rezago, max_rezago + 1):
            par = pd.concat([serie["oni"].shift(rezago), serie[columna]], axis=1).dropna()
            if len(par) < min_observaciones:
                continue
            filas.append({
                "variable": etiqueta,
                "rezago": rezago,
                "correlacion": float(par.iloc[:, 0].corr(par.iloc[:, 1])),
                "n": int(len(par)),
            })
    return pd.DataFrame(filas)


def mejor_rezago_enso(datos: dict[str, pd.DataFrame], variable: str = "captura_t",
                      max_rezago: int = 12, min_observaciones: int = 12) -> dict | None:
    """Rezago del ONI (meses) con mayor correlacion absoluta con la variable."""
    etiqueta = VARIABLES_ENSO.get(variable, variable)
    tabla = correlacion_enso(datos, max_rezago, min_observaciones)
    tabla = tabla[tabla["variable"] == etiqueta]
    if tabla.empty:
        return None
    fila = tabla.loc[tabla["correlacion"].abs().idxmax()]
    return {"rezago": int(fila["rezago"]), "correlacion": float(fila["correlacion"]),
            "n": int(fila["n"])}


def regresion_variable_enso(datos: dict[str, pd.DataFrame], variable: str = "captura_t",
                            rezago: int = 0) -> dict:
    """Modelo lineal de una variable del sector en funcion del ONI.

    El coeficiente mide cuantas unidades cambia la variable por cada grado de
    calentamiento (ONI). Con ``rezago`` positivo el ONI se adelanta al efecto
    sectorial; con negativo, la respuesta aparece rezagada respecto del ONI.
    """
    serie = serie_enso(datos)
    tabla = pd.DataFrame({
        "oni": serie["oni"].shift(rezago),
        variable: serie[variable],
    }).dropna()
    modelo = entrenar_regresion(tabla[["oni"]], tabla[variable])
    modelo["rezago"] = rezago
    return modelo


def _metricas(y_real, y_pred) -> dict:
    return {
        "r2": float(r2_score(y_real, y_pred)),
        "mae": float(mean_absolute_error(y_real, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_real, y_pred))),
    }


def entrenar_regresion(X: pd.DataFrame, y: pd.Series,
                       test_size: float = 0.2, semilla: int = 42,
                       min_muestras: int = 6) -> dict:
    """Entrena una regresion lineal y devuelve modelo, predicciones y metricas."""
    if len(X) < min_muestras:
        raise ValueError(
            f"Se requieren al menos {min_muestras} observaciones para entrenar el modelo; "
            f"hay {len(X)}."
        )
    X_entrena, X_prueba, y_entrena, y_prueba = train_test_split(
        X, y, test_size=test_size, random_state=semilla, shuffle=False
    )
    modelo = LinearRegression()
    modelo.fit(X_entrena, y_entrena)
    prediccion = modelo.predict(X_prueba)
    resultado = {
        "modelo": modelo,
        "coeficientes": dict(zip(X.columns, modelo.coef_.tolist())),
        "intercepto": float(modelo.intercept_),
        "prediccion": prediccion,
        "y_prueba": y_prueba.to_numpy(),
        "fechas_prueba": X_prueba.index,
    }
    resultado.update(_metricas(y_prueba, prediccion))
    return resultado


def regresion_produccion_tiempo(datos: dict[str, pd.DataFrame]) -> dict:
    """Modelo 1: produccion de harina en funcion del tiempo."""
    serie = datos["produccion"].groupby("fecha")["toneladas"].sum().sort_index()
    X = pd.DataFrame({"t": np.arange(len(serie))}, index=serie.index)
    return entrenar_regresion(X, serie)


def regresion_exportaciones_captura(datos: dict[str, pd.DataFrame],
                                    rezago: int = 2) -> dict:
    """Modelo 2: volumen exportado en funcion de la captura rezagada.

    La captura se desplaza ``rezago`` meses porque la anchoveta se procesa y
    luego se embarca, por lo que las exportaciones reaccionan con retraso.
    """
    serie = serie_consolidada(datos)
    tabla = pd.DataFrame({
        "captura_rezagada_t": serie["captura_t"].shift(rezago),
        "exportado_t": serie["exportado_t"],
    }).dropna()
    return entrenar_regresion(tabla[["captura_rezagada_t"]], tabla["exportado_t"])


def regresion_exportaciones_multiple(datos: dict[str, pd.DataFrame],
                                     rezagos: tuple[int, ...] = (1, 2)) -> dict:
    """Modelo 3: exportaciones segun la captura de varios meses anteriores.

    Los rezagos sucesivos capturan la estacionalidad de las temporadas de
    pesca: la anchoveta de varios meses alimenta las exportaciones del mes.
    """
    serie = serie_consolidada(datos)
    X = pd.DataFrame(
        {f"captura_lag{rezago}": serie["captura_t"].shift(rezago) for rezago in rezagos}
    )
    tabla = pd.concat([X, serie["exportado_t"]], axis=1).dropna()
    return entrenar_regresion(tabla[X.columns], tabla["exportado_t"])


def analisis_economico(datos: dict[str, pd.DataFrame]) -> dict:
    """Estima el impacto economico de la menor captura y de las restricciones.

    Compara el periodo observado con lineas de referencia para cuantificar
    ingresos FOB no percibidos y caidas de captura/produccion/exportacion.
    Las comparaciones usan ventanas equivalentes cuando el ultimo anio esta
    incompleto.
    """
    resultado = {
        "comparativo_anual": pd.DataFrame(),
        "comparativo_ene_jul": pd.DataFrame(),
        "resumen_anual": pd.DataFrame(),
        "resumen_ene_jul": {},
    }

    anual = serie_anual_enso(datos).copy()
    if not anual.empty:
        anual["anio"] = anual.index.astype(int)
        anual["completo"] = anual.get("meses", 12) >= 12
        completos = anual[anual["completo"] & (anual.index <= 2025)].copy()
        base = completos.loc[completos.index.intersection(range(2017, 2026))]
        if base.empty:
            base = completos
        if not base.empty:
            ref_valor = float(base["valor_usd"].mean()) if "valor_usd" in base.columns else np.nan
            ref_captura = float(base["captura_t"].mean())
            ref_export = float(base["exportado_t"].mean()) if "exportado_t" in base.columns else np.nan
            filas = []
            for anio, fila in completos.iterrows():
                valor = float(fila.get("valor_usd", np.nan))
                brecha_valor = ref_valor - valor if pd.notna(ref_valor) and pd.notna(valor) else np.nan
                filas.append({
                    "anio": int(anio),
                    "oni_promedio": float(fila.get("oni", np.nan)),
                    "fase_aprox": "El Nino" if float(fila.get("oni", 0)) >= UMBRAL_ENSO else (
                        "La Nina" if float(fila.get("oni", 0)) <= -UMBRAL_ENSO else "Neutral"),
                    "captura_t": float(fila.get("captura_t", np.nan)),
                    "produccion_t": float(fila.get("produccion_t", np.nan)),
                    "exportado_t": float(fila.get("exportado_t", np.nan)),
                    "valor_usd": valor,
                    "brecha_captura_t": ref_captura - float(fila.get("captura_t", np.nan)),
                    "brecha_exportado_t": ref_export - float(fila.get("exportado_t", np.nan))
                    if pd.notna(ref_export) else np.nan,
                    "ingreso_no_percibido_usd": max(brecha_valor, 0) if pd.notna(brecha_valor) else np.nan,
                    "diferencia_vs_referencia_usd": brecha_valor,
                })
            tabla = pd.DataFrame(filas).sort_values("anio")
            resultado["comparativo_anual"] = tabla
            resultado["resumen_anual"] = pd.DataFrame([{
                "referencia": f"Promedio {int(base.index.min())}-{int(base.index.max())} (anos completos)",
                "captura_referencia_t": ref_captura,
                "exportado_referencia_t": ref_export,
                "valor_referencia_usd": ref_valor,
                "ingreso_no_percibido_acumulado_usd": float(
                    tabla["ingreso_no_percibido_usd"].fillna(0).sum()),
            }])

    eq = desembarque_periodo_equivalente(datos, list(range(1, 8)))
    if not eq.empty:
        ref_eq = eq.loc[eq.index.intersection(range(2017, 2026))]
        if ref_eq.empty:
            ref_eq = eq[eq.index < eq.index.max()]
        base_eq = ref_eq.mean(numeric_only=True) if not ref_eq.empty else pd.Series(dtype=float)
        tabla_eq = eq.reset_index().rename(columns={"anio": "anio"})
        if not base_eq.empty and "valor_usd" in tabla_eq.columns:
            tabla_eq["brecha_valor_vs_referencia_usd"] = float(base_eq.get("valor_usd", np.nan)) - tabla_eq["valor_usd"]
        if not base_eq.empty:
            tabla_eq["brecha_captura_vs_referencia_t"] = float(base_eq.get("desembarque_t", np.nan)) - tabla_eq["desembarque_t"]
        resultado["comparativo_ene_jul"] = tabla_eq
        if 2026 in eq.index and not base_eq.empty:
            actual = eq.loc[2026]
            previo = eq.loc[2025] if 2025 in eq.index else None
            resumen = {
                "anio": 2026,
                "periodo": "Ene-Jul",
                "valor_usd": float(actual.get("valor_usd", np.nan)),
                "captura_t": float(actual.get("desembarque_t", np.nan)),
                "referencia_valor_usd": float(base_eq.get("valor_usd", np.nan)),
                "referencia_captura_t": float(base_eq.get("desembarque_t", np.nan)),
                "ingreso_no_percibido_vs_referencia_usd": float(base_eq.get("valor_usd", np.nan) - actual.get("valor_usd", np.nan))
                if pd.notna(actual.get("valor_usd", np.nan)) and pd.notna(base_eq.get("valor_usd", np.nan)) else np.nan,
                "brecha_captura_vs_referencia_t": float(base_eq.get("desembarque_t", np.nan) - actual.get("desembarque_t", np.nan)),
            }
            if previo is not None:
                resumen["brecha_valor_vs_2025_usd"] = float(previo.get("valor_usd", np.nan) - actual.get("valor_usd", np.nan))
                resumen["brecha_captura_vs_2025_t"] = float(previo.get("desembarque_t", np.nan) - actual.get("desembarque_t", np.nan))
            resultado["resumen_ene_jul"] = resumen
    return resultado


def analisis_climatico(datos: dict[str, pd.DataFrame]) -> dict:
    """Caracteriza el comportamiento de las capturas por fase ENSO."""
    serie = serie_enso(datos)
    fases = serie[serie["fase"].isin(["El Nino", "La Nina", "Neutral"])].copy()
    if fases.empty:
        fases = serie[serie["fase"].isin(["El Ni�o", "La Ni�a", "Neutral"])].copy()
    # Normalizar etiquetas por si vienen con acentos distintos
    fases["fase_norm"] = fases["fase"].replace({"El Ni�o": "El Nino", "La Ni�a": "La Nina"})

    resumen = pd.DataFrame()
    if not fases.empty:
        filas = []
        for fase, grupo in fases.groupby("fase_norm"):
            capt = grupo["captura_t"].dropna()
            filas.append({
                "fase": fase,
                "meses": int(len(capt)),
                "captura_promedio_t": float(capt.mean()) if not capt.empty else np.nan,
                "captura_mediana_t": float(capt.median()) if not capt.empty else np.nan,
                "captura_desv_std_t": float(capt.std()) if len(capt) > 1 else np.nan,
                "captura_min_t": float(capt.min()) if not capt.empty else np.nan,
                "captura_max_t": float(capt.max()) if not capt.empty else np.nan,
                "produccion_promedio_t": float(grupo["produccion_t"].dropna().mean()) if "produccion_t" in grupo else np.nan,
                "exportado_promedio_t": float(grupo["exportado_t"].dropna().mean()) if "exportado_t" in grupo else np.nan,
                "precio_promedio_usd_t": float(grupo["precio_usd_t"].dropna().mean()) if "precio_usd_t" in grupo else np.nan,
            })
        resumen = pd.DataFrame(filas)
        orden = {"La Nina": 0, "Neutral": 1, "El Nino": 2}
        if not resumen.empty:
            resumen = resumen.sort_values("fase", key=lambda s: s.map(orden).fillna(9)).reset_index(drop=True)

    comparativa = comparacion_fases(datos).copy()
    if not comparativa.empty and "fase" in comparativa.columns:
        comparativa["fase"] = comparativa["fase"].replace({"El Ni�o": "El Nino", "La Ni�a": "La Nina"})

    anual = serie_anual_enso(datos).copy()
    if not anual.empty:
        anual = anual.reset_index()
        anual["fase_anual"] = anual["oni"].apply(
            lambda v: "El Nino" if v >= UMBRAL_ENSO else ("La Nina" if v <= -UMBRAL_ENSO else "Neutral"))

    por_temporada = serie_temporadas(datos).copy()
    if not por_temporada.empty and "oni_medio" in por_temporada.columns:
        por_temporada["fase_temporada"] = por_temporada["oni_medio"].apply(
            lambda v: "El Nino" if pd.notna(v) and v >= UMBRAL_ENSO else (
                "La Nina" if pd.notna(v) and v <= -UMBRAL_ENSO else (
                    "Neutral" if pd.notna(v) else "Sin dato")))
    return {
        "resumen_fases": resumen,
        "comparativa_desestacionalizada": comparativa,
        "serie_mensual": fases.reset_index() if not fases.empty else pd.DataFrame(),
        "resumen_anual": anual,
        "resumen_temporadas": por_temporada,
    }


def analisis_comercial(datos: dict[str, pd.DataFrame]) -> dict:
    """Analiza precios, exportaciones, ingresos y concentracion de destinos."""
    exportaciones = datos.get("exportaciones", pd.DataFrame()).copy()
    precios = datos.get("precios", pd.DataFrame()).copy()
    serie = serie_enso(datos).copy()

    mensual = exportaciones.groupby("fecha", as_index=False).agg(
        volumen_t=("volumen_t", "sum"),
        valor_usd=("valor_usd", "sum"),
    ) if not exportaciones.empty else pd.DataFrame(columns=["fecha", "volumen_t", "valor_usd"])
    if not mensual.empty:
        mensual["precio_fob_usd_t"] = np.where(
            mensual["volumen_t"] > 0, mensual["valor_usd"] / mensual["volumen_t"], np.nan)
        mensual = mensual.sort_values("fecha")
        mensual["var_interanual_valor_pct"] = mensual["valor_usd"].pct_change(12) * 100
        mensual["var_interanual_volumen_pct"] = mensual["volumen_t"].pct_change(12) * 100

    destinos = pd.DataFrame()
    concentracion = {"disponible": False, "mensaje": "No hay desglose por pais destino en la serie actual."}
    if not exportaciones.empty and "pais_destino" in exportaciones.columns:
        destinos = exportaciones.groupby("pais_destino", as_index=False).agg(
            volumen_t=("volumen_t", "sum"),
            valor_usd=("valor_usd", "sum"),
        ).sort_values("valor_usd", ascending=False)
        total_valor = destinos["valor_usd"].sum()
        if total_valor > 0:
            destinos["participacion_valor_pct"] = destinos["valor_usd"] / total_valor * 100
            destinos["participacion_volumen_pct"] = destinos["volumen_t"] / destinos["volumen_t"].sum() * 100 if destinos["volumen_t"].sum() else np.nan
        distintos = [d for d in destinos["pais_destino"].dropna().unique().tolist() if d not in ("Total", "TOTAL", "total")]
        if len(distintos) >= 1:
            shares = (destinos.loc[destinos["pais_destino"].isin(distintos), "valor_usd"] / total_valor).fillna(0)
            hhi = float((shares ** 2).sum()) if not shares.empty else np.nan
            top = destinos.iloc[0]
            china = destinos[destinos["pais_destino"].str.contains("China", case=False, na=False)]
            concentracion = {
                "disponible": True,
                "destinos_distintos": int(len(distintos)),
                "principal_destino": str(top["pais_destino"]),
                "principal_participacion_pct": float(top.get("participacion_valor_pct", np.nan)),
                "china_participacion_pct": float(china["participacion_valor_pct"].iloc[0]) if not china.empty else np.nan,
                "hhi": hhi,
            }
        elif len(destinos) == 1 and str(destinos.iloc[0]["pais_destino"]).lower() == "total":
            concentracion = {
                "disponible": False,
                "mensaje": "La serie de exportaciones esta agregada como 'Total'; para medir dependencia por pais (p. ej. China) se requiere cargar el consolidado SUNAT con desglose por destino.",
            }

    precios_ref = precios.copy()
    if not precios_ref.empty and "producto" in precios_ref.columns and (precios_ref["producto"] == "harina").any():
        precios_ref = precios_ref[precios_ref["producto"] == "harina"]
    if not precios_ref.empty and "fuente" in precios_ref.columns and (precios_ref["fuente"] == "BCRP - Export").any():
        precios_ref = precios_ref[precios_ref["fuente"] == "BCRP - Export"]
    serie_precios = precios_ref.groupby("fecha", as_index=False)["precio_usd_t"].mean().sort_values("fecha") if not precios_ref.empty else pd.DataFrame()

    por_fase = pd.DataFrame()
    if not serie.empty and "fase" in serie.columns:
        tmp = serie.copy()
        tmp["fase_norm"] = tmp["fase"].replace({"El Ni�o": "El Nino", "La Ni�a": "La Nina"})
        tmp = tmp[tmp["fase_norm"].isin(["El Nino", "La Nina", "Neutral"])]
        if not tmp.empty:
            por_fase = tmp.groupby("fase_norm", as_index=False).agg(
                meses=("fase_norm", "count"),
                exportado_t=("exportado_t", "mean"),
                valor_usd=("valor_usd", "mean"),
                precio_usd_t=("precio_usd_t", "mean"),
            )
            orden = {"La Nina": 0, "Neutral": 1, "El Nino": 2}
            por_fase = por_fase.sort_values("fase_norm", key=lambda s: s.map(orden).fillna(9))

    anual = serie_anual_enso(datos).copy()
    if not anual.empty:
        anual = anual.reset_index()
        if "valor_usd" in anual.columns and "exportado_t" in anual.columns:
            anual["precio_fob_implicito_usd_t"] = np.where(
                anual["exportado_t"] > 0, anual["valor_usd"] / anual["exportado_t"], np.nan)

    return {
        "mensual": mensual,
        "destinos": destinos,
        "concentracion": concentracion,
        "serie_precios": serie_precios,
        "por_fase": por_fase,
        "anual": anual,
    }


def respuesta_pregunta_central(datos: dict[str, pd.DataFrame]) -> dict:
    """Integra hallazgos economicos, climaticos y comerciales para la pregunta central."""
    economico = analisis_economico(datos)
    climatico = analisis_climatico(datos)
    comercial = analisis_comercial(datos)
    anual = serie_anual_enso(datos)
    correlaciones = correlaciones_anuales_enso(datos) if not anual.empty else pd.DataFrame()
    ajuste_captura = ajuste_anual_enso(datos, "captura_t") if len(anual.dropna(subset=["oni", "captura_t"])) >= 3 else None
    ajuste_valor = None
    if not anual.empty and "valor_usd" in anual.columns and len(anual.dropna(subset=["oni", "valor_usd"])) >= 3:
        ajuste_valor = ajuste_anual_enso(datos, "valor_usd")
    return {
        "economico": economico,
        "climatico": climatico,
        "comercial": comercial,
        "correlaciones_anuales": correlaciones,
        "ajuste_captura": ajuste_captura,
        "ajuste_valor": ajuste_valor,
    }


def resumen_ejecutivo(datos: dict[str, pd.DataFrame]) -> list[str]:
    """Genera las frases del resumen ejecutivo a partir de los datos."""
    indicadores = kpis(datos["produccion"], datos["precios"], datos["exportaciones"])
    lineas = []

    if indicadores["var_produccion"] is not None:
        sentido = "cayo" if indicadores["var_produccion"] < 0 else "crecio"
        lineas.append(
            f"La produccion mensual de harina {sentido} "
            f"{abs(indicadores['var_produccion']):.1f} % respecto al mismo mes del ano anterior."
        )
    if indicadores["var_precio"] is not None:
        sentido = "subio" if indicadores["var_precio"] > 0 else "bajo"
        lineas.append(
            f"El precio de referencia {sentido} {abs(indicadores['var_precio']):.1f} % en el mismo periodo."
        )
    mejor = mejor_rezago(datos, min_observaciones=24)
    if mejor is not None:
        r = mejor["correlacion"]
        fuerza = "alta" if abs(r) > 0.7 else "moderada" if abs(r) > 0.4 else "baja"
        direccion = "por delante" if mejor["rezago"] >= 0 else "por detras"
        lineas.append(
            f"La captura de anchoveta explica mejor las exportaciones con un rezago de "
            f"{abs(mejor['rezago'])} mes(es) (r = {r:.2f}, relacion {fuerza}); la captura va {direccion}."
        )
    else:
        lineas.append(
            "Con el rango seleccionado no hay suficientes meses para estimar la "
            "relacion captura-exportaciones; amplia el rango de fechas."
        )
    comparativa = comparacion_fases(datos)
    nino = (comparativa[comparativa["variable"] == "Captura (t)"]
            if "variable" in comparativa.columns else comparativa.iloc[0:0])
    nino = nino[nino["fase"].isin(["El Nino", "El Ni�o"])] if "fase" in nino.columns else nino
    if not nino.empty and int(nino.iloc[0]["meses"]) >= 6:
        fila = nino.iloc[0]
        lineas.append(
            f"En los {int(fila['meses'])} meses con fase El Nino la captura promedio fue de "
            f"{fila['promedio']:,.0f} t ({fila['var_vs_neutral']:+.1f} % frente a su patron "
            "estacional), lo que confirma el efecto del calentamiento del mar sobre la anchoveta."
        )
    eco = analisis_economico(datos)
    resumen_eq = eco.get("resumen_ene_jul", {})
    if resumen_eq and pd.notna(resumen_eq.get("ingreso_no_percibido_vs_referencia_usd")):
        brecha = float(resumen_eq["ingreso_no_percibido_vs_referencia_usd"])
        if brecha > 0:
            lineas.append(
                f"En Ene-Jul 2026 el valor FOB exportado fue USD {brecha/1e6:,.1f} millones menor "
                "que el promedio Ene-Jul 2017-2025, una aproximacion al ingreso no percibido en ese periodo."
            )
    comercial = analisis_comercial(datos)
    conc = comercial.get("concentracion", {})
    if conc.get("disponible") and pd.notna(conc.get("principal_participacion_pct")):
        linea = (f"El principal destino concentra {conc['principal_participacion_pct']:.1f} % del valor exportado")
        if pd.notna(conc.get("china_participacion_pct")):
            linea += f" y China representa {conc['china_participacion_pct']:.1f} %"
        linea += "; la dependencia comercial debe monitorearse junto con precio y volumen."
        lineas.append(linea)
    elif conc.get("mensaje"):
        lineas.append(
            "El analisis comercial muestra precios, volumen y valor FOB, pero la dependencia por pais "
            "requiere exportaciones desagregadas por destino (p. ej. consolidado SUNAT)."
        )
    lineas.append(
        "La caida de 2026 se asocia a la suspension precautoria de la pesca y a las "
        "condiciones oceanograficas calidas reportadas por IMARPE."
    )
    return lineas


if __name__ == "__main__":
    datos = cargar_datos()
    print("=== Resumen ejecutivo ===")
    for linea in resumen_ejecutivo(datos):
        print(f" - {linea}")

    print("\n=== Correlaciones ===")
    print(matriz_correlacion(datos).round(3))

    print("\n=== Correlacion captura vs exportaciones por rezago ===")
    rezagos = correlacion_rezagada(datos)
    for _, fila in rezagos.iterrows():
        print(f"  rezago {int(fila['rezago']):+3d}: r = {fila['correlacion']:+.3f}")
    mejor = mejor_rezago(datos)
    print(f"  Mejor rezago: {mejor['rezago']} meses (r = {mejor['correlacion']:.3f})")

    print("\n=== Modelo 1: produccion ~ tiempo ===")
    m1 = regresion_produccion_tiempo(datos)
    print(f"R2={m1['r2']:.3f}  MAE={m1['mae']:.0f} t  RMSE={m1['rmse']:.0f} t")

    print(f"\n=== Modelo 2: exportaciones ~ captura (rezago {mejor['rezago']}) ===")
    m2 = regresion_exportaciones_captura(datos, rezago=mejor["rezago"])
    print(f"R2={m2['r2']:.3f}  MAE={m2['mae']:.0f} t  RMSE={m2['rmse']:.0f} t")
    print(f"Coeficientes: {m2['coeficientes']}")

    print("\n=== Modelo 3: exportaciones ~ captura de meses previos ===")
    m3 = regresion_exportaciones_multiple(datos)
    print(f"R2={m3['r2']:.3f}  MAE={m3['mae']:.0f} t  RMSE={m3['rmse']:.0f} t")
    print(f"Coeficientes: {m3['coeficientes']}")

    print("\n=== Efecto del Fenomeno del Nino (ENSO) ===")
    comparativa = comparacion_fases(datos)
    if not comparativa.empty:
        print(comparativa.round(1).to_string(index=False))
        print("\n  Correlacion anual ONI ~ variable del sector:")
        print(correlaciones_anuales_enso(datos).round(3).to_string(index=False))
        modelo_enso = regresion_anual_enso(datos, "captura_t")
        print(f"\n  Captura anual ~ ONI anual: R2={modelo_enso['r2']:.3f}  "
              f"coeficiente={modelo_enso['coeficientes']['oni']:,.0f} t por grado de ONI")

    print("\n=== Comparativo 2015-2026: El Nino y el desembarque de anchoveta ===")
    comparativo = comparativo_anual_enso(datos)
    if not comparativo.empty:
        print(comparativo.round(3).to_string())
        completos = comparativo[comparativo["completo"]]
        prueba = test_oni_desembarque(completos.loc[2017:2025], x="oni", y="captura_t")
        print(f"\n  Anual 2017-2025 (ONI promedio vs desembarque): "
              f"r={prueba['r']:.3f}  p={prueba['p_valor']:.3f}  "
              f"rho={prueba['r_spearman']:.3f}  R2={prueba['r2']:.3f}  "
              f"pendiente={prueba['pendiente']:,.0f} t/grado  n={prueba['n']}")
        if not prueba["significativo"]:
            print("  -> relacion negativa consistente pero NO significativa al 5%: "
                  "evidencia indicativa, no concluyente.")

    print("\n=== El ano 2020: cuarentena, temporadas y demanda ===")
    pandemia = analisis_pandemia(datos)
    if pandemia:
        base = pandemia["base"]
        precios = pandemia["precios"]
        for _, fila in base.iterrows():
            semestre = fila["semestre"]
            precios_sem = precios[precios["semestre"] == semestre]
            precios_sem = precios_sem.iloc[0] if not precios_sem.empty else None
            print(f"  {semestre}: desembarque {fila['anio_2020']/1e6:.3f} Mt "
                  f"({fila['desvio_pre_pct']:+.1f}% vs base 2015-2019, "
                  f"{fila['desvio_post_pct']:+.1f}% vs base 2021-2024)")
            if precios_sem is not None:
                print(f"      precio {precios_sem['precio_2020']:,.0f} USD/t "
                      f"({precios_sem['desvio_precio_pct']:+.1f}%) | "
                      f"tasa de exportacion {precios_sem['tasa_2020']:.1f}% "
                      f"vs {precios_sem['tasa_pre_prom']:.1f}% "
                      f"({precios_sem['desvio_tasa_pct']:+.1f}%) | "
                      f"valor exportado {precios_sem['valor_2020']/1e6:,.0f} M USD "
                      f"({precios_sem['desvio_valor_pct']:+.1f}%)")
        print("  -> El desembarque sigue el calendario pesquero; la firma de la "
              "pandemia aparece en el precio y la tasa de exportacion.")

    print("\n=== Temporadas de pesca de anchoveta ===")
    temporadas = serie_temporadas(datos)
    if not temporadas.empty:
        print(temporadas[["anio", "temporada", "inicio", "fin", "desembarque_t",
                          "oni_medio", "oni_max", "pct_del_ano", "oficial",
                          "completa"]].round(2).to_string(index=False))


_MEMO_ANALISIS = {}
_FIRMAS_DATOS = {}


def _firma_datos(datos: dict) -> tuple:
    identificador = id(datos)
    registro = _FIRMAS_DATOS.get(identificador)
    if registro is not None and registro[0] is datos:
        return registro[1]
    partes = []
    for nombre, tabla in datos.items():
        if isinstance(tabla, pd.DataFrame):
            partes.append((
                nombre, tuple(tabla.columns), len(tabla),
                int(pd.util.hash_pandas_object(tabla, index=True).sum()),
            ))
        else:
            partes.append((nombre, repr(tabla)))
    firma = tuple(partes)
    _FIRMAS_DATOS[identificador] = (datos, firma)
    return firma


def _normalizar_clave(valor):
    if isinstance(valor, list):
        return tuple(_normalizar_clave(item) for item in valor)
    if isinstance(valor, tuple):
        return tuple(_normalizar_clave(item) for item in valor)
    if isinstance(valor, dict):
        return tuple(sorted(
            (clave, _normalizar_clave(item)) for clave, item in valor.items()
        ))
    return valor


def _cachear_analisis(func):
    @_wraps(func)
    def envoltorio(datos, *args, **kwargs):
        clave = (
            func.__name__, _firma_datos(datos),
            tuple(_normalizar_clave(arg) for arg in args),
            tuple(sorted((clave, _normalizar_clave(valor))
                         for clave, valor in kwargs.items())),
        )
        if clave not in _MEMO_ANALISIS:
            if len(_MEMO_ANALISIS) >= 512:
                _MEMO_ANALISIS.clear()
            _MEMO_ANALISIS[clave] = func(datos, *args, **kwargs)
        return _copy.deepcopy(_MEMO_ANALISIS[clave])

    return envoltorio


for _nombre in (
    "serie_consolidada", "correlaciones_captura", "serie_enso",
    "comparacion_fases", "serie_anual_enso", "ajuste_anual_enso",
    "correlacion_enso", "serie_temporadas", "comparativo_anual_enso",
    "desembarque_periodo_equivalente", "analisis_pandemia",
    "analisis_economico", "analisis_climatico", "analisis_comercial",
    "respuesta_pregunta_central", "resumen_ejecutivo",
):
    globals()[_nombre] = _cachear_analisis(globals()[_nombre])
