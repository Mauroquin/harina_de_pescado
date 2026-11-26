"""Dashboard interactivo del mercado peruano de harina de pescado.

Aplicacion Streamlit que integra los datos del repositorio SQLite y presenta
KPIs, series de tiempo, correlaciones y las predicciones de los modelos de
regresion lineal, con filtros dinamicos y resumen ejecutivo.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import analysis
from database import DB_PATH, read_table, seed_demo_data, table_is_empty

st.set_page_config(
    page_title="Harina de pescado en el Perú",
    page_icon="🐟",
    layout="wide",
)

TITULO = "Harina de pescado en el Perú: la historia detrás de los datos"

# Estilos del modo presentación: texto grande y sin controles de Streamlit,
# para proyectar sin que el público vea botones de edición.
CSS_PRESENTACION = """
<style>
  [data-testid="stHeader"],
  [data-testid="stToolbar"],
  [data-testid="stDecoration"] {display: none;}

  #MainMenu, footer {visibility: hidden;}

  [data-testid="stMainBlockContainer"] {
      padding-top: 1.4rem;
      padding-bottom: 2.5rem;
      max-width: 1500px;
  }

  html {font-size: 19px;}

  [data-testid="stMarkdownContainer"] p,
  [data-testid="stMarkdownContainer"] li {
      font-size: 1.12rem;
      line-height: 1.55;
  }

  h1 {font-size: 46px !important; line-height: 1.15 !important;}
  h2 {font-size: 36px !important; line-height: 1.2 !important;}
  h3 {font-size: 26px !important;}

  [data-testid="stMetricValue"] {font-size: 38px; line-height: 1.1;}
  [data-testid="stMetricLabel"] p {font-size: 1.02rem;}
  [data-testid="stMetricDelta"] {font-size: 1rem;}

  [data-testid="stCaptionContainer"] p {font-size: 1.02rem; line-height: 1.45;}
  [data-testid="stAlert"] p {font-size: 1.1rem;}

  .stButton button {font-size: 1.05rem; padding: 0.55rem 1.1rem;}
  [data-testid="stSegmentedControl"] button {font-size: 1.02rem;}
</style>
"""


def _param_presentacion() -> bool:
    """Lee ?presentacion=1 para abrir el dashboard ya en modo presentación."""
    valor = st.query_params.get("presentacion")
    if isinstance(valor, (list, tuple)):
        valor = valor[0] if valor else None
    return str(valor).strip().lower() in {"1", "true", "si", "sí"}


def _css_presentacion(ocultar_sidebar: bool) -> str:
    if not ocultar_sidebar:
        return CSS_PRESENTACION
    return CSS_PRESENTACION.replace(
        "</style>",
        """
  [data-testid="stSidebar"],
  [data-testid="stSidebarCollapsedControl"] {display: none;}
</style>""",
    )


@st.cache_data(show_spinner=False)
def cargar(db_path: str) -> dict[str, pd.DataFrame]:
    if table_is_empty("produccion", db_path):
        seed_demo_data(db_path)
    return analysis.cargar_datos(db_path)


def _linea_tendencia(figura: go.Figure, tabla: pd.DataFrame, x: str, y: str,
                     color: str = "#6b7280", grupo: str | None = None) -> go.Figure:
    def agregar(sub: pd.DataFrame, nombre: str) -> None:
        par = sub[[x, y]].apply(pd.to_numeric, errors="coerce").dropna()
        if len(par) < 2:
            return
        pendiente, intercepto = np.polyfit(
            par[x].to_numpy(float), par[y].to_numpy(float), 1,
        )
        xs = np.linspace(float(par[x].min()), float(par[x].max()), 100)
        figura.add_trace(go.Scatter(
            x=xs, y=pendiente * xs + intercepto, mode="lines", name=nombre,
            line=dict(color=color, dash="dash"), hoverinfo="skip",
        ))

    if grupo and grupo in tabla.columns:
        for valor, sub in tabla.groupby(grupo, dropna=False):
            agregar(sub, f"Tendencia {valor}")
    else:
        agregar(tabla, "Tendencia")
    return figura


@st.cache_data(show_spinner=False, max_entries=128)
def _figura_mapa(geo: pd.DataFrame, anio_mapa: int | None,
                 modo_mapa: str) -> go.Figure:
    por_anio = modo_mapa == "Por año" and anio_mapa is not None
    sub = geo[geo["anio"] == anio_mapa] if por_anio else geo
    max_t = float(sub["toneladas"].max()) if not sub.empty else 1.0
    etiquetas = {
        "toneladas": "Captura (t)",
        "millones_t": "Captura (mill. t)",
        "zona": "Zona",
        "anio": "Año",
    }
    comun = dict(
        lat="lat", lon="lon", size="toneladas", color="toneladas",
        hover_name="zona", size_max=50, color_continuous_scale="Blues",
        labels=etiquetas,
        title=(f"Zonas de captura y cantidad — {anio_mapa}" if por_anio
               else "Zonas de captura y cantidad por año"),
        projection="natural earth",
    )
    if por_anio:
        figura = px.scatter_geo(
            sub,
            hover_data={"anio": True, "lat": False, "lon": False,
                        "toneladas": ":,.0f", "millones_t": ":.2f"},
            **comun,
        )
    else:
        figura = px.scatter_geo(
            sub,
            animation_frame="anio",
            hover_data={"lat": False, "lon": False,
                        "toneladas": ":,.0f", "millones_t": ":.2f"},
            range_color=[0, max_t] if max_t > 0 else None,
            **comun,
        )
    figura.update_geos(
        visible=True, showcountries=True, countrycolor="#cbd5e1",
        showcoastlines=True, coastlinecolor="#94a3b8",
        showland=True, landcolor="#f8fafc",
        showocean=True, oceancolor="#e0f2fe",
        lataxis_range=[-19, 0], lonaxis_range=[-84, -68],
    )
    figura.update_layout(
        margin=dict(l=0, r=0, t=40, b=0), coloraxis_colorbar_title="t",
    )
    return figura


def formato_variacion(valor: float | None) -> str:
    if valor is None:
        return "sin dato"
    flecha = "▲" if valor >= 0 else "▼"
    return f"{flecha} {valor:.1f} % interanual"


MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun",
         "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]

ESCENAS = [
    "1 · El desplome",
    "2 · El océano",
    "3 · La cadena",
    "4 · El año 2020",
    "5 · ¿Y ahora?",
]


def _fmt_t(valor: float) -> str:
    return f"{valor:,.0f} t"


def _fmt_mt(valor: float) -> str:
    return f"{valor / 1e6:,.2f} Mt"


def _fmt_usd_m(valor: float | None) -> str:
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return "sin dato"
    return f"USD {valor / 1e6:,.1f} M"


def _variacion(actual: float, base: float) -> float:
    return (actual / base - 1) * 100 if base else float("nan")


def _delta(actual: float, base: float, referencia: str) -> str:
    return f"{_variacion(actual, base):+.1f} % vs {referencia}"


def _periodo(serie: pd.DataFrame, anio: int, columna: str) -> float:
    """Total (o promedio, si es precio) de enero a julio de un año."""
    bloque = serie.loc[f"{anio}-01-01":f"{anio}-07-01", columna]
    return float(bloque.mean() if columna == "precio_usd_t" else bloque.sum())


def _escena_1(datos: dict[str, pd.DataFrame]) -> None:
    st.markdown("## 2026: la captura cayó 73 % y arrastró la producción")
    st.caption(
        "Enero–julio de 2026 frente al mismo periodo de 2025. Es la comparación "
        "válida: la serie de 2026 solo llega a julio."
    )

    serie = analysis.serie_consolidada(datos)
    captura_2026 = _periodo(serie, 2026, "captura_t")
    captura_2025 = _periodo(serie, 2025, "captura_t")
    produccion_2026 = _periodo(serie, 2026, "produccion_t")
    produccion_2025 = _periodo(serie, 2025, "produccion_t")
    exportado_2026 = _periodo(serie, 2026, "exportado_t")
    exportado_2025 = _periodo(serie, 2025, "exportado_t")
    precio_2026 = _periodo(serie, 2026, "precio_usd_t")
    precio_2025 = _periodo(serie, 2025, "precio_usd_t")

    columnas = st.columns(4)
    columnas[0].metric(
        "Captura Ene–Jul 2026", _fmt_t(captura_2026),
        _delta(captura_2026, captura_2025, "Ene–Jul 2025"),
        border=True,
        chart_data=serie.loc["2024-08-01":"2026-07-01", "captura_t"].tolist(),
    )
    columnas[1].metric(
        "Producción Ene–Jul 2026", _fmt_t(produccion_2026),
        _delta(produccion_2026, produccion_2025, "Ene–Jul 2025"),
        border=True,
        chart_data=serie.loc["2024-08-01":"2026-07-01", "produccion_t"].tolist(),
    )
    columnas[2].metric(
        "Exportación Ene–Jul 2026", _fmt_t(exportado_2026),
        _delta(exportado_2026, exportado_2025, "Ene–Jul 2025"),
        border=True,
        chart_data=serie.loc["2024-08-01":"2026-07-01", "exportado_t"].tolist(),
    )
    columnas[3].metric(
        "Precio medio Ene–Jul 2026", f"{precio_2026:,.0f} USD/t",
        _delta(precio_2026, precio_2025, "Ene–Jul 2025"),
        delta_color="off", border=True,
        chart_data=serie.loc["2024-08-01":"2026-07-01", "precio_usd_t"].tolist(),
    )

    opciones = {
        "Captura": ("captura_t", "Toneladas"),
        "Producción": ("produccion_t", "Toneladas"),
        "Exportación": ("exportado_t", "Toneladas"),
        "Precio": ("precio_usd_t", "USD/t"),
    }
    variable = st.segmented_control(
        "Variable del gráfico", list(opciones), default="Captura", key="s1_variable",
        wrap=True,
    )
    if variable is None:
        variable = "Captura"
    columna, unidad = opciones[variable]

    mensual = serie.loc["2024-01-01":"2026-12-31", [columna]].reset_index()
    mensual["Año"] = mensual["fecha"].dt.year.astype(str)
    mensual["Mes"] = mensual["fecha"].dt.month
    mensual = mensual[mensual["Año"].isin(["2024", "2025", "2026"])]

    figura = px.line(
        mensual, x="Mes", y=columna, color="Año", markers=True,
        labels={columna: unidad, "Mes": "Mes"},
        color_discrete_map={"2024": "#94a3b8", "2025": "#2563eb", "2026": "#dc2626"},
        title=f"{variable} mensual: 2024, 2025 y 2026",
    )
    figura.update_xaxes(tickmode="array", tickvals=list(range(1, 13)), ticktext=MESES)
    figura.update_layout(
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(
        figura, width="stretch",
        alt=f"Comparación mensual de {variable.lower()} entre 2024, 2025 y 2026",
    )

    st.info(
        f"**La caída es de oferta.** Entre enero y julio de 2026 se desembarcaron "
        f"{captura_2026 / 1e6:.2f} Mt de anchoveta, un "
        f"{abs(_variacion(captura_2026, captura_2025)):.0f} % menos que en el mismo "
        f"periodo de 2025. La producción de harina cayó en la misma proporción porque "
        f"se estima con un rendimiento del 23 %. El precio, en cambio, subió "
        f"{_variacion(precio_2026, precio_2025):.0f} %: la menor oferta presionó el mercado."
    )
    st.caption(
        "La suspensión precautoria de la pesca (R.M. 00162-2026-PRODUCE) y las "
        "condiciones cálidas del mar explican la caída; el detalle está en las "
        "escenas 2 y 3."
    )


def _escena_2(datos: dict[str, pd.DataFrame]) -> None:
    st.markdown("## El océano explica parte de la caída, no toda")
    st.caption(
        "Relación anual entre el índice ONI y el desembarque de anchoveta. Solo se "
        "usan años completos; 2026 queda fuera porque llega a julio."
    )

    comparativo = analysis.comparativo_anual_enso(datos)
    completos = comparativo[comparativo["completo"]].copy()

    col_a, col_b = st.columns(2)
    indicador = col_a.segmented_control(
        "Indicador ENSO", ["ONI promedio", "ONI máximo"],
        default="ONI promedio", key="s2_indicador", wrap=True,
    )
    ventana = col_b.segmented_control(
        "Ventana", ["2015–2025", "2017–2025"],
        default="2017–2025", key="s2_ventana", wrap=True,
    )
    if indicador is None:
        indicador = "ONI promedio"
    if ventana is None:
        ventana = "2017–2025"

    x = "oni" if indicador == "ONI promedio" else "oni_max"
    desde = 2015 if ventana == "2015–2025" else 2017
    tabla = completos.loc[desde:2025].dropna(subset=[x, "captura_t"]).copy()
    prueba = analysis.test_oni_desembarque(tabla, x=x, y="captura_t")

    puntos = tabla.reset_index()
    figura = px.scatter(
        puntos, x=x, y="captura_t",
        hover_data={"anio": True, x: ":.2f", "captura_t": ":,.0f"},
        labels={x: f"{indicador} del año (°C)",
                "captura_t": "Desembarque anual (t)"},
        title=f"Desembarque anual vs. {indicador.lower()}, {ventana}",
    )
    _linea_tendencia(figura, puntos, x, "captura_t")
    figura.update_traces(
        marker=dict(size=11, color="#2563eb", line=dict(width=1, color="white")),
        selector=dict(mode="markers"),
    )
    for anio in (2015, 2023):
        if anio in tabla.index:
            fila = tabla.loc[anio]
            figura.add_annotation(
                x=float(fila[x]), y=float(fila["captura_t"]), text=str(anio),
                showarrow=True, arrowhead=2, ax=0, ay=-28,
                font=dict(size=11, color="#334155"),
            )
    figura.update_yaxes(tickformat=",.0f")
    st.plotly_chart(
        figura, width="stretch",
        alt=f"Dispersión del desembarque anual de anchoveta frente al {indicador.lower()}",
    )

    columnas = st.columns(4)
    columnas[0].metric("Correlación (r)", f"{prueba['r']:.2f}", border=True)
    columnas[1].metric("Varianza explicada (R²)",
                       f"{prueba['r2'] * 100:.0f} %", border=True)
    columnas[2].metric("Pendiente",
                       f"{prueba['pendiente'] / 1e6:+.2f} Mt/°C", border=True)
    columnas[3].metric(
        "p-valor", f"{prueba['p_valor']:.3f}",
        "significativa" if prueba["significativo"] else "no concluyente",
        delta_color="off", border=True,
    )

    if prueba["p_valor"] < 0.05:
        veredicto = "La relación es estadísticamente significativa al 5 %."
    else:
        veredicto = (
            "La relación es negativa y consistente, pero con pocos años no alcanza "
            "significancia estadística al 5 %."
        )
    st.info(
        f"Cada grado adicional de ONI se asocia con **"
        f"{abs(prueba['pendiente']) / 1e6:.2f} Mt menos** de anchoveta al año "
        f"(r = {prueba['r']:.2f}, R² = {prueba['r2'] * 100:.0f} %, n = {prueba['n']}). "
        f"{veredicto} El ONI es un factor relevante, pero no el único: también pesan "
        "las cuotas y las suspensiones precautorias."
    )

    temporadas = analysis.serie_temporadas(datos)
    t1 = temporadas[
        (temporadas["temporada"] == 1)
        & temporadas["completa"]
        & (temporadas["anio"] >= 2017)
    ]
    prueba_t1 = analysis.test_oni_desembarque(t1, "oni_medio", "desembarque_t")
    if prueba_t1["n"] >= 3:
        st.caption(
            f"En la primera temporada de pesca (abr–jul), la ventana de mayor volumen, "
            f"la relación es más nítida: r = {prueba_t1['r']:.2f}, "
            f"p = {prueba_t1['p_valor']:.3f}, "
            f"R² = {prueba_t1['r2'] * 100:.0f} % (n = {prueba_t1['n']})."
        )


def _escena_3(datos: dict[str, pd.DataFrame]) -> None:
    st.markdown("## La captura de hace 2 meses explica cerca de dos tercios de las exportaciones")
    st.caption(
        "La anchoveta se procesa y se embarca después de la pesca. Por eso la "
        "correlación contemporánea es débil y el rezago importa."
    )

    serie = analysis.serie_consolidada(datos)
    rezago = st.slider(
        "Rezago de la captura (meses)", 0, 6, 2, 1,
        help="0 compara la captura del mismo mes; 2, la de hace dos meses.",
        key="s3_rezago",
    )
    par = pd.DataFrame({
        "captura_rezagada": serie["captura_t"].shift(rezago),
        "exportado_t": serie["exportado_t"],
    }).dropna()
    modelo = analysis.regresion_exportaciones_captura(datos, rezago=rezago)
    r = float(par["captura_rezagada"].corr(par["exportado_t"]))

    puntos = par.reset_index()
    figura = px.scatter(
        puntos, x="captura_rezagada", y="exportado_t",
        labels={
            "captura_rezagada": f"Captura de anchoveta hace {rezago} mes(es) (t)",
            "exportado_t": "Volumen exportado (t)",
        },
        title=f"Exportaciones vs. captura rezagada {rezago} mes(es)",
    )
    _linea_tendencia(figura, puntos, "captura_rezagada", "exportado_t")
    figura.update_xaxes(tickformat=",.0f")
    figura.update_yaxes(tickformat=",.0f")
    st.plotly_chart(
        figura, width="stretch",
        alt=f"Dispersión del volumen exportado frente a la captura rezagada {rezago} meses",
    )

    columnas = st.columns(4)
    columnas[0].metric("Correlación (r)", f"{r:.2f}", border=True)
    columnas[1].metric("R² del modelo", f"{modelo['r2']:.2f}", border=True)
    columnas[2].metric("MAE", f"{modelo['mae']:,.0f} t", border=True)
    columnas[3].metric("Observaciones", f"{len(par):,}", border=True)

    contemporanea = analysis.correlaciones_captura(datos)
    fila_cont = contemporanea[contemporanea["variable"] == "Exportación (t)"]
    r_cont = (float(fila_cont["r_contemporanea"].iloc[0])
              if not fila_cont.empty else float("nan"))
    st.info(
        f"Con **{rezago} mes(es)** de rezago, r = {r:.2f} y el modelo con validación "
        f"reporta R² = {modelo['r2']:.2f}. La correlación contemporánea es "
        f"{r_cont:+.2f}: mirar el mismo mes esconde la relación. El mejor rezago de "
        "la serie es **2 meses** (r ≈ 0.72)."
    )

    with st.expander("Ver la correlación para todos los rezagos"):
        tabla = analysis.correlacion_rezagada(datos, max_rezago=6,
                                              min_observaciones=24)
        figura_lag = px.bar(
            tabla, x="rezago", y="correlacion",
            labels={"rezago": "Rezago (meses)",
                    "correlacion": "Correlación con exportaciones"},
            title="Correlación captura–exportaciones por rezago",
        )
        figura_lag.add_hline(y=0, line_color="#6b7280", line_width=1)
        st.plotly_chart(
            figura_lag, width="stretch",
            alt="Correlación entre la captura y las exportaciones para cada rezago",
        )


def _escena_4(datos: dict[str, pd.DataFrame]) -> None:
    st.markdown("## 2020: la pandemia se ve en el precio, no en la captura")
    st.caption(
        "La cuarentena nacional se decretó el 16 de marzo de 2020 y se levantó el "
        "1 de julio de 2020. El contraste es descriptivo, no causal."
    )

    pandemia = analysis.analisis_pandemia(datos)
    if not pandemia:
        st.warning("Sin datos suficientes para el contraste de 2020.")
        return

    base = pandemia["base"]
    precios = pandemia["precios"]
    h1 = base[base["semestre"] == "Ene-Jun"]
    h2 = base[base["semestre"] == "Jul-Dic"]
    p1 = precios[precios["semestre"] == "Ene-Jun"]
    h1 = h1.iloc[0] if not h1.empty else None
    h2 = h2.iloc[0] if not h2.empty else None
    p1 = p1.iloc[0] if not p1.empty else None
    if h1 is None or h2 is None or p1 is None:
        st.warning("Sin datos suficientes para el contraste de 2020.")
        return

    columnas = st.columns(4)
    columnas[0].metric(
        "Desembarque Ene–Jun 2020", f"{h1['anio_2020'] / 1e6:.2f} Mt",
        f"{h1['desvio_pre_pct']:+.1f} % vs 2015–2019", border=True,
    )
    columnas[1].metric(
        "Precio Ene–Jun 2020", f"{p1['precio_2020']:,.0f} USD/t",
        f"{p1['desvio_precio_pct']:+.1f} % vs 2015–2019",
        delta_color="off", border=True,
    )
    columnas[2].metric(
        "Tasa de exportación Ene–Jun 2020", f"{p1['tasa_2020']:.1f} %",
        f"{p1['tasa_2020'] - p1['tasa_pre_prom']:+.1f} pts vs 2015–2019",
        delta_color="off", border=True,
    )
    columnas[3].metric(
        "Valor exportado Ene–Jun 2020", f"USD {p1['valor_2020'] / 1e6:,.0f} M",
        f"{p1['desvio_valor_pct']:+.1f} % vs 2015–2019", border=True,
    )

    indicador = st.segmented_control(
        "Indicador del gráfico",
        ["Desembarque semestral", "Precio de la harina", "Tasa de exportación"],
        default="Desembarque semestral", key="s4_indicador", wrap=True,
    )
    if indicador is None:
        indicador = "Desembarque semestral"

    if indicador == "Desembarque semestral":
        tabla = pandemia["semestres"]
        tabla = tabla[tabla["anio"] <= 2025]
        pivote = tabla.pivot(index="anio", columns="semestre",
                             values="desembarque_t")
        figura = go.Figure()
        for semestre, color in (("Ene-Jun", "#93c5fd"), ("Jul-Dic", "#1d4ed8")):
            if semestre not in pivote.columns:
                continue
            valores = pivote[semestre]
            colores = ["#dc2626" if a == 2020 else color for a in valores.index]
            figura.add_trace(go.Bar(
                x=valores.index.astype(str), y=valores.values, name=semestre,
                marker_color=colores,
                hovertemplate="%{x}<br>" + semestre + ": %{y:,.0f} t<extra></extra>",
            ))
        figura.update_layout(
            title="Desembarque semestral de anchoveta (2020 en rojo)",
            barmode="group", xaxis=dict(title="Año"),
            yaxis=dict(title="Toneladas"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02),
        )
        st.plotly_chart(
            figura, width="stretch",
            alt="Desembarque semestral de anchoveta con 2020 resaltado",
        )
        lectura = (
            f"El primer semestre de 2020 cae {h1['desvio_pre_pct']:+.1f} % frente a "
            f"la base 2015–2019, pero el segundo sube {h2['desvio_pre_pct']:+.1f} %. "
            "La pesca no se detuvo: se reprogramó."
        )
    elif indicador == "Precio de la harina":
        serie = analysis.serie_enso(datos).loc["2018-01-01":"2022-12-31"]
        figura = go.Figure()
        figura.add_trace(go.Scatter(
            x=serie.index, y=serie["precio_usd_t"], mode="lines",
            name="Precio de la harina (USD/t)",
            line=dict(color="#d97706", width=2),
            hovertemplate="%{x|%b-%Y}<br>%{y:,.0f} USD/t<extra></extra>",
        ))
        figura.add_vrect(
            x0="2020-03-16", x1="2020-07-01",
            fillcolor="rgba(220, 38, 38, 0.12)", line_width=0, layer="below",
            annotation_text="cuarentena", annotation_position="top left",
        )
        figura.update_layout(
            title="Precio de la harina durante la pandemia",
            xaxis=dict(title="Mes"), yaxis=dict(title="USD por tonelada"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02),
        )
        st.plotly_chart(
            figura, width="stretch",
            alt="Precio mensual de la harina entre 2018 y 2022 con la cuarentena resaltada",
        )
        lectura = (
            f"El precio del primer semestre de 2020 promedió "
            f"{p1['precio_2020']:,.0f} USD/t, {p1['desvio_precio_pct']:+.1f} % frente "
            "a la base. Cayó pese a que la oferta también cayó: la firma es de demanda."
        )
    else:
        anual = pandemia["anual"].copy()
        anual["tasa"] = anual["exportado_t"] / anual["captura_t"] * 100
        colores = ["#dc2626" if a == 2020 else "#2563eb" for a in anual.index]
        figura = go.Figure(go.Bar(
            x=anual.index.astype(str), y=anual["tasa"], marker_color=colores,
            hovertemplate="%{x}<br>Tasa: %{y:.1f} %<extra></extra>",
        ))
        figura.update_layout(
            title="Tasa de exportación: parte del desembarque que sale al exterior",
            xaxis=dict(title="Año"), yaxis=dict(title="% del desembarque"),
        )
        st.plotly_chart(
            figura, width="stretch",
            alt="Tasa de exportación anual de harina de pescado con 2020 resaltado",
        )
        lectura = (
            f"En el primer semestre de 2020 la tasa de exportación fue "
            f"{p1['tasa_2020']:.1f} %, frente a {p1['tasa_pre_prom']:.1f} % en "
            "2015–2019. Se exportó proporcionalmente mucho menos: el choque fue de "
            "demanda."
        )

    st.info(lectura)
    st.warning(
        "**Límite de la lectura.** El contraste 2020 vs. 2015–2019 es descriptivo: "
        "mezcla el efecto pandémico con el ciclo ENSO, el calendario de temporadas y "
        "las cuotas. No se estima un modelo causal."
    )


def _escena_5(datos: dict[str, pd.DataFrame]) -> None:
    st.markdown("## ¿Y ahora? Prueba un escenario")
    st.caption(
        "El simulador usa la relación histórica entre el ONI y la captura "
        "(2017–2025). No es un pronóstico oficial: es un ejercicio de sensibilidad."
    )

    comparativo = analysis.comparativo_anual_enso(datos)
    completos = comparativo[comparativo["completo"]].loc[2017:2025]
    anual = analysis.serie_anual_enso(datos).loc[completos.index]
    prueba = analysis.test_oni_desembarque(completos, "oni", "captura_t")
    modelo_export = analysis.regresion_exportaciones_captura(datos, rezago=2)
    serie = analysis.serie_consolidada(datos)
    captura_2025 = float(serie.loc["2025", "captura_t"].sum())
    produccion_2025 = float(serie.loc["2025", "produccion_t"].sum())
    exportado_2025 = float(serie.loc["2025", "exportado_t"].sum())
    valor_2025 = float(serie.loc["2025", "valor_usd"].sum())

    col_a, col_b, col_c = st.columns(3)
    oni = col_a.slider(
        "ONI promedio anual esperado (°C)", -1.0, 2.5, 1.8, 0.1,
        help="+0,5 °C ya es El Niño; +1,5 °C es un evento fuerte.",
        key="s5_oni",
    )
    factor = col_b.slider(
        "Cuotas y suspensiones (% de lo normal)", 50, 120, 60, 5,
        help="100 % = operación normal. Menos de 100 % representa cuotas bajas "
             "o suspensiones precautorias.",
        key="s5_factor",
    )
    precio = col_c.slider(
        "Precio de la harina (USD/t)", 1000, 3000, 2000, 50, key="s5_precio",
    )

    captura = max(prueba["intercepto"] + prueba["pendiente"] * oni, 0) * factor / 100
    produccion = captura * 0.23
    exportado_mensual = float(modelo_export["modelo"].predict(
        pd.DataFrame({"captura_rezagada_t": [captura / 12]})
    )[0])
    exportado = max(exportado_mensual, 0) * 12
    ingreso = exportado * precio

    columnas = st.columns(4)
    columnas[0].metric(
        "Captura anual", _fmt_mt(captura),
        _delta(captura, captura_2025, "2025"), border=True,
    )
    columnas[1].metric(
        "Producción de harina", _fmt_t(produccion),
        _delta(produccion, produccion_2025, "2025"), border=True,
    )
    columnas[2].metric(
        "Exportación estimada", _fmt_t(exportado),
        _delta(exportado, exportado_2025, "2025"), border=True,
    )
    columnas[3].metric(
        "Ingreso exportador", f"USD {ingreso / 1e6:,.0f} M",
        _delta(ingreso, valor_2025, "2025"), border=True,
    )

    x_min = min(anual["oni"].min() - 0.2, oni - 0.2)
    x_max = max(anual["oni"].max() + 0.2, oni + 0.2)
    x_linea = np.linspace(x_min, x_max, 80)
    y_linea = prueba["intercepto"] + prueba["pendiente"] * x_linea
    residuos = anual["captura_t"] - (
        prueba["intercepto"] + prueba["pendiente"] * anual["oni"]
    )
    sigma = float(residuos.std(ddof=2))

    puntos = anual.reset_index()
    figura = px.scatter(
        puntos, x="oni", y="captura_t",
        hover_data={"anio": True, "oni": ":.2f", "captura_t": ":,.0f"},
        labels={"oni": "ONI promedio anual (°C)",
                "captura_t": "Captura anual (t)"},
        title="Captura anual vs. ONI: historia y escenario",
    )
    _linea_tendencia(figura, puntos, "oni", "captura_t")
    figura.update_traces(
        marker=dict(size=11, color="#2563eb", line=dict(width=1, color="white")),
        selector=dict(mode="markers"),
    )
    figura.add_trace(go.Scatter(
        x=np.concatenate([x_linea, x_linea[::-1]]),
        y=np.concatenate([y_linea + 1.96 * sigma,
                          (y_linea - 1.96 * sigma)[::-1]]),
        fill="toself", fillcolor="rgba(37, 99, 235, 0.12)",
        line=dict(width=0), name="Banda ±2σ", hoverinfo="skip",
    ))
    figura.add_trace(go.Scatter(
        x=[oni], y=[captura], mode="markers",
        marker=dict(symbol="star", size=20, color="#dc2626",
                    line=dict(width=1, color="white")),
        name="Escenario",
    ))
    figura.add_vline(
        x=oni, line_dash="dot", line_color="#dc2626",
        annotation_text="ONI del escenario", annotation_position="top",
    )
    figura.update_yaxes(tickformat=",.0f")
    st.plotly_chart(
        figura, width="stretch",
        alt="Captura anual histórica frente al ONI y punto del escenario simulado",
    )

    st.info(
        f"Con un ONI de **{oni:.1f} °C** y una operación al **{factor} %** de lo "
        f"normal, el modelo proyecta **{captura / 1e6:.2f} Mt** de anchoveta, "
        f"**{produccion / 1e3:,.0f} mil t** de harina y "
        f"**{exportado / 1e3:,.0f} mil t** exportadas. A {precio:,.0f} USD/t, el "
        f"ingreso exportador sería de **USD {ingreso / 1e6:,.0f} M**. La banda es "
        f"amplia: el ONI explica solo {prueba['r2'] * 100:.0f} % de la variación "
        "anual, así que esto es un escenario, no un pronóstico."
    )
    st.caption(
        "La exportación se estima con el modelo de captura rezagada 2 meses; el "
        "ingreso usa el precio que elijas. Las cuotas y suspensiones no están "
        "modeladas: el deslizador solo las representa como un factor de escala."
    )


def _navegacion_escenas(presentacion: bool = False) -> int:
    if "escena_idx" not in st.session_state:
        st.session_state.escena_idx = 0
    if "selector_escena" not in st.session_state:
        st.session_state.selector_escena = ESCENAS[st.session_state.escena_idx]

    def _sincronizar() -> None:
        st.session_state.escena_idx = ESCENAS.index(st.session_state.selector_escena)

    def _mover(delta: int) -> None:
        nuevo = min(max(st.session_state.escena_idx + delta, 0), len(ESCENAS) - 1)
        st.session_state.escena_idx = nuevo
        st.session_state.selector_escena = ESCENAS[nuevo]

    st.segmented_control(
        "Recorrido de la historia", ESCENAS, key="selector_escena",
        on_change=_sincronizar, wrap=True,
    )
    idx = st.session_state.escena_idx
    col_prev, col_info, col_next = st.columns([1, 4, 1])
    col_prev.button(
        "← Anterior", disabled=idx == 0, on_click=_mover, args=(-1,),
        key="btn_anterior", shortcut="PageUp" if presentacion else None,
    )
    if presentacion:
        col_info.caption(
            f"Escena {idx + 1} de {len(ESCENAS)} · **PageDown** avanza y "
            "**PageUp** retrocede"
        )
    else:
        col_info.caption(
            f"Escena {idx + 1} de {len(ESCENAS)} · usa el selector o los "
            "botones para avanzar"
        )
    col_next.button(
        "Siguiente →", disabled=idx == len(ESCENAS) - 1,
        on_click=_mover, args=(1,), key="btn_siguiente",
        shortcut="PageDown" if presentacion else None,
    )
    st.progress((idx + 1) / len(ESCENAS))
    return idx


def render_historia(datos: dict[str, pd.DataFrame], presentacion: bool = False) -> None:
    st.markdown("### La historia en cinco escenas")
    st.caption(
        "Un recorrido de la caída de 2026 a sus causas y consecuencias. Cada escena "
        "tiene un mensaje, un gráfico y una interacción."
    )
    idx = _navegacion_escenas(presentacion)
    st.divider()
    funciones = (_escena_1, _escena_2, _escena_3, _escena_4, _escena_5)
    funciones[idx](datos)


def render_metodo(datos: dict[str, pd.DataFrame]) -> None:
    st.markdown("### Método, fuentes y límites")
    st.caption(
        "Cómo se construyó el repositorio, qué modelos se usan y qué no se puede "
        "concluir con estos datos."
    )

    st.markdown("#### Fuentes")
    fuentes = pd.DataFrame([
        {"Fuente": "PRODUCE / IMARPE", "Tipo": "Datos abiertos",
         "Uso": "Producción, cuotas, temporadas y suspensiones"},
        {"Fuente": "BCRPData", "Tipo": "API de datos abiertos",
         "Uso": "Precios, exportaciones y desembarque de anchoveta"},
        {"Fuente": "NOAA CPC", "Tipo": "Datos abiertos",
         "Uso": "Índice ONI para el análisis ENSO"},
        {"Fuente": "INEI", "Tipo": "Datos abiertos",
         "Uso": "Estadísticas del sector y precios"},
        {"Fuente": "SUNAT (Aduanas)", "Tipo": "Datos abiertos",
         "Uso": "Exportaciones por país de destino"},
        {"Fuente": "PRODUCE / IMARPE / portales", "Tipo": "Web scraping",
         "Uso": "Noticias, comunicados y precios de referencia"},
    ])
    st.dataframe(fuentes, width="stretch", hide_index=True,
                 alt="Fuentes de datos del proyecto")

    st.markdown("#### Pipeline")
    st.markdown(
        "1. **Extracción** — descarga de datasets oficiales y web scraping.\n"
        "2. **Almacenamiento** — consolidación en SQLite con tablas normalizadas.\n"
        "3. **Integración y limpieza** — unión por `fecha`, `producto` y "
        "`pais_destino`; manejo de nulos y unidades.\n"
        "4. **Análisis exploratorio** — series de tiempo, variaciones y "
        "correlaciones.\n"
        "5. **Modelamiento** — regresión lineal con validación "
        "entrenamiento/prueba.\n"
        "6. **Visualización** — este dashboard, con un modo Historia y un modo "
        "Explorar."
    )

    st.markdown("#### Pregunta central y analisis integrados (2015-2026)")
    st.markdown(
        "**Pregunta central:** ¿En que medida las variaciones oceanograficas y las "
        "restricciones de captura afectan la produccion de harina de pescado, las "
        "exportaciones y los ingresos economicos del sector pesquero peruano durante "
        "el periodo 2015-2026?"
    )
    st.markdown(
        "- **Analisis economico:** estima brechas de captura, produccion, exportacion y valor FOB "
        "frente a referencias comparables (promedio 2017-2025 y ventana Ene-Jul), interpretadas como "
        "ingresos no generados (proxy), no como perdidas contables auditadas.\n"
        "- **Analisis climatico:** compara capturas por fases El Nino / La Nina / Neutral (ONI, umbral ±0,5 °C) "
        "con enfoques desestacionalizado, anual y por temporadas de pesca.\n"
        "- **Analisis comercial:** analiza precio FOB implicito, volumen y valor exportado por fase ENSO y "
        "concentracion por destino; la dependencia especifica de China requiere exportaciones SUNAT "
        "desagregadas por pais (`pais_destino` distinto de Total)."
    )

    st.markdown("#### Modelos")
    modelos = pd.DataFrame([
        {"Modelo": "Produccion ~ tiempo",
         "Variable dependiente": "Produccion de harina",
         "Predictores": "Tiempo"},
        {"Modelo": "Exportaciones ~ captura (rezago 2)",
         "Variable dependiente": "Volumen exportado",
         "Predictores": "Captura de anchoveta de hace 2 meses"},
        {"Modelo": "Exportaciones ~ captura (lags 1 y 2)",
         "Variable dependiente": "Volumen exportado",
         "Predictores": "Captura de anchoveta de hace 1 y 2 meses"},
        {"Modelo": "Captura anual ~ ONI anual",
         "Variable dependiente": "Captura anual de anchoveta",
         "Predictores": "ONI promedio del ano"},
    ])
    st.dataframe(modelos, width="stretch", hide_index=True,
                 alt="Modelos de regresion lineal del proyecto")
    st.caption(
        "Metricas de validacion: R2, MAE y RMSE sobre una division "
        "entrenamiento/prueba. El R2 de un modelo no es lo mismo que el cuadrado "
        "de la correlacion del grafico: el primero evalua la capacidad de "
        "prediccion fuera de la muestra."
    )

    st.markdown("#### Decisiones metodologicas")
    st.markdown(
        "- **ONI**: Oceanic Nino Index (NOAA CPC), media movil de tres meses "
        "centrada en cada mes. Valores >= +0,5 C indican El Nino y <= -0,5 C, "
        "La Nina.\n"
        "- **Desembarque**: serie BCRP `PN01848AM`, consumo industrial de "
        "anchoveta (harina y aceite). No es la captura total del sector.\n"
        "- **Temporadas**: ventanas de las resoluciones de PRODUCE. Para 2015 T1 "
        "y 2018 T1 no se hallo resolucion y se usa la ventana estandar, marcada "
        "como estimada.\n"
        "- **2026**: el desembarque llega hasta julio y el ONI hasta agosto. Por "
        "eso las comparaciones usan enero-julio y los ajustes anuales excluyen "
        "2026.\n"
        "- **Ingresos no generados:** se aproximan con brechas de valor FOB exportado "
        "frente a referencias historicas comparables; no implican causalidad unica ni "
        "perdida contable exacta.\n"
        "- **Dependencia de China:** se cuantifica solo con exportaciones desagregadas por "
        "destino; si la serie es agregada (Total), el dashboard reporta la limitacion.\n"
        "- **2020**: el contraste es descriptivo; no se estima un modelo causal "
        "del efecto pandemia.\n"
        "- **Potencia estadistica**: nueve observaciones anuales no permiten "
        "detectar efectos medianos. Un p-valor alto significa \"no concluyente\", "
        "no \"no existe relacion\"."
    )

    st.markdown("#### Glosario")
    glosario = pd.DataFrame([
        {"Término": "ONI", "Significado":
         "Índice de anomalía de temperatura del Pacífico ecuatorial."},
        {"Término": "ENSO", "Significado":
         "El Niño–Oscilación del Sur: ciclo cálido/frío del Pacífico."},
        {"Término": "LMTCP", "Significado":
         "Límite Máximo Total de Captura Permisible de la Zona Norte-Centro."},
        {"Término": "Desembarque", "Significado":
         "Anchoveta descargada para consumo industrial; materia prima de la harina."},
        {"Término": "Rezago", "Significado":
         "Meses de diferencia entre la captura y la exportación."},
        {"Término": "R²", "Significado":
         "Proporción de la variación explicada por el modelo."},
    ])
    st.dataframe(glosario, width="stretch", hide_index=True,
                 alt="Glosario de términos del dashboard")

    st.markdown("#### Descargar datos")
    with st.expander("Exportar una tabla del repositorio a CSV"):
        tabla = st.selectbox("Tabla", sorted(datos.keys()), key="metodo_tabla")
        csv = datos[tabla].to_csv(index=False).encode("utf-8")
        st.download_button(
            "Descargar CSV", csv, file_name=f"{tabla}.csv", mime="text/csv",
            key="metodo_descarga",
        )


def render_resumen_anual(produccion: pd.DataFrame, precios: pd.DataFrame,
                         exportaciones: pd.DataFrame, captura: pd.DataFrame) -> None:
    serie = analysis.serie_consolidada({
        "captura": captura, "produccion": produccion,
        "precios": precios, "exportaciones": exportaciones,
    })
    if serie.empty:
        st.info("Sin datos para construir el resumen anual con los filtros seleccionados.")
        return

    anual = (
        serie.assign(anio=serie.index.year)
        .groupby("anio")
        .agg(
            captura_t=("captura_t", "sum"),
            produccion_t=("produccion_t", "sum"),
            exportado_t=("exportado_t", "sum"),
            valor_usd=("valor_usd", "sum"),
            precio_usd_t=("precio_usd_t", "mean"),
        )
        .sort_index()
    )
    cobertura = serie.notna().groupby(serie.index.year).sum()
    columnas = ["captura_t", "produccion_t", "exportado_t", "precio_usd_t"]
    anual["completo"] = cobertura.reindex(columns=columnas, fill_value=0).min(axis=1) >= 12
    anios = anual.index.astype(int).tolist()

    def _numero(valor: float, escala: float = 1, decimales: int = 0) -> str:
        if pd.isna(valor):
            return "—"
        return f"{valor / escala:,.{decimales}f}"

    with st.container(border=True):
        st.markdown("### Resumen anual comparativo")
        st.caption(
            "Totales anuales de captura, producción y exportación, valor FOB y precio "
            "medio. Responde a los filtros de la barra lateral; la producción se estima "
            "con un rendimiento del 23 % y el precio es un promedio anual."
        )
        col_rango, col_cobertura = st.columns([2, 1])
        with col_rango:
            if len(anios) > 1:
                desde, hasta = st.slider(
                    "Rango de años", min_value=anios[0], max_value=anios[-1],
                    value=(anios[0], anios[-1]), step=1, key="anual_rango",
                )
            else:
                desde = hasta = anios[0]
                st.caption(f"Año disponible: {anios[0]}")
        with col_cobertura:
            cobertura_sel = st.segmented_control(
                "Cobertura", ["Todos", "Solo completos"],
                default="Todos", key="anual_cobertura", wrap=True,
            )
        if cobertura_sel is None:
            cobertura_sel = "Todos"

        tabla = anual.loc[desde:hasta].copy()
        if cobertura_sel == "Solo completos":
            tabla = tabla[tabla["completo"]]

        if tabla.empty:
            st.info("No hay años con datos para los filtros seleccionados.")
            return

        variacion = tabla["captura_t"].where(tabla["completo"]).pct_change() * 100
        tabla_mostrar = pd.DataFrame({
            "Año": tabla.index.astype(int),
            "Captura (t)": [_numero(v) for v in tabla["captura_t"]],
            "Producción (t)": [_numero(v) for v in tabla["produccion_t"]],
            "Exportación (t)": [_numero(v) for v in tabla["exportado_t"]],
            "Valor FOB (USD M)": [_numero(v, 1e6, 1) for v in tabla["valor_usd"]],
            "Precio medio (USD/t)": [_numero(v) for v in tabla["precio_usd_t"]],
            "Var. captura": [
                "—" if pd.isna(v) else f"{v:+.1f} %" for v in variacion
            ],
            "Estado": [
                "completo" if c else "parcial" for c in tabla["completo"]
            ],
        })
        st.dataframe(
            tabla_mostrar, width="stretch", hide_index=True,
            alt="Resumen anual de captura, producción, exportación, valor FOB y precio",
        )

        col_nota, col_descarga = st.columns([5, 1.5], vertical_alignment="bottom")
        with col_nota:
            st.caption(
                "Los años parciales se marcan como 'parcial': 2026 llega hasta julio "
                "(captura hasta agosto) y no es comparable con años cerrados. Por eso "
                "su variación interanual se omite."
            )
        with col_descarga:
            csv = tabla.reset_index().to_csv(index=False).encode("utf-8")
            st.download_button(
                "Descargar CSV", csv, file_name="resumen_anual.csv",
                mime="text/csv", key="descarga_resumen_anual",
            )


def main() -> None:
    if "presentacion" not in st.session_state:
        st.session_state.presentacion = _param_presentacion()
    if st.session_state.presentacion:
        modo_previo = st.session_state.get("modo_dashboard", "Historia")
        st.html(_css_presentacion(ocultar_sidebar=modo_previo != "Explorar"))

    st.title(TITULO)
    st.caption(
        "Fuentes: PRODUCE, IMARPE, BCRP, INEI y SUNAT · "
        "Repositorio híbrido (datos abiertos + web scraping)"
    )

    datos = cargar(str(DB_PATH))

    col_modo, col_pres = st.columns([5, 1.6], vertical_alignment="bottom")
    modo = col_modo.segmented_control(
        "Cómo quieres recorrer el dashboard",
        ["Historia", "Explorar", "Método"],
        default="Historia",
        key="modo_dashboard",
        help=(
            "Historia: recorrido guiado de 5 escenas. "
            "Explorar: filtros y todas las gráficas. "
            "Método: fuentes, modelos y límites."
        ),
        wrap=True,
    )
    presentacion = col_pres.toggle(
        "Modo presentación",
        key="presentacion",
        help=(
            "Amplía el texto, oculta los controles de Streamlit y activa "
            "PageDown / PageUp para avanzar de escena. También puedes abrir "
            "la URL con ?presentacion=1."
        ),
    )
    if modo is None:
        modo = "Historia"
    if modo == "Historia":
        render_historia(datos, presentacion=presentacion)
        return
    if modo == "Método":
        render_metodo(datos)
        return
    st.caption(
        "**Modo Explorar:** los filtros de la barra lateral afectan a las secciones "
        "generales. Los bloques de ENSO, comparativo 2015–2026 y 2020 usan ventanas "
        "fijas y lo indican en su propio texto."
    )

    st.sidebar.header("Filtros")
    produccion = datos["produccion"]
    precios = datos["precios"]
    exportaciones = datos["exportaciones"]
    captura = datos["captura"]

    fechas = pd.concat([
        produccion["fecha"], precios["fecha"],
        exportaciones["fecha"], captura["fecha"],
    ])
    minimo, maximo = fechas.min().date(), fechas.max().date()

    with st.sidebar.form("filtros_explorar", clear_on_submit=False):
        rango = st.date_input(
            "Rango de fechas", (minimo, maximo),
            min_value=minimo, max_value=maximo, key="rango_fechas",
        )
        productos = sorted(produccion["producto"].unique())
        producto_sel = st.multiselect(
            "Producto", productos, default=productos, key="producto_sel",
        )
        zonas = sorted(captura["zona"].unique())
        zona_sel = st.multiselect(
            "Zona de captura", zonas, default=zonas, key="zona_sel",
        )
        paises = sorted(exportaciones["pais_destino"].unique())
        pais_sel = st.multiselect(
            "País destino", paises, default=paises, key="pais_sel",
        )
        st.form_submit_button("Aplicar filtros", use_container_width=True)

    if isinstance(rango, tuple) and len(rango) == 2:
        inicio, fin = pd.Timestamp(rango[0]), pd.Timestamp(rango[1])
    else:
        inicio, fin = pd.Timestamp(minimo), pd.Timestamp(maximo)

    prod = produccion[
        produccion["producto"].isin(producto_sel)
        & produccion["fecha"].between(inicio, fin)
    ]
    prec = precios[precios["producto"].isin(producto_sel) & precios["fecha"].between(inicio, fin)]
    expo = exportaciones[
        exportaciones["producto"].isin(producto_sel)
        & exportaciones["pais_destino"].isin(pais_sel)
        & exportaciones["fecha"].between(inicio, fin)
    ]
    capt = captura[captura["zona"].isin(zona_sel) & captura["fecha"].between(inicio, fin)]

    indicadores = analysis.kpis(prod, prec, expo)
    columnas = st.columns(4)
    columnas[0].metric("Producción (t)", f"{indicadores['produccion_ultima']:,.0f}",
                       formato_variacion(indicadores["var_produccion"]))
    columnas[1].metric("Precio (USD/t)", f"{indicadores['precio_ultimo']:,.1f}",
                       formato_variacion(indicadores["var_precio"]))
    columnas[2].metric("Exportación (USD)", f"{indicadores['exportacion_ultima']:,.0f}",
                       formato_variacion(indicadores["var_exportacion"]))
    columnas[3].metric("Captura (t)", f"{capt['toneladas'].sum():,.0f}",
                       "total del periodo")

    st.subheader("Resumen ejecutivo")
    for linea in analysis.resumen_ejecutivo({"produccion": prod, "precios": prec,
                                             "exportaciones": expo, "captura": capt,
                                             "enso": datos["enso"]}):
        st.write("· " + linea)

    render_resumen_anual(prod, prec, expo, capt)

    st.subheader("Evolución temporal")
    serie_prod = prod.groupby("fecha")["toneladas"].sum().rename("Producción (t)")
    serie_capt = capt.groupby("fecha")["toneladas"].sum().rename("Captura (t)")
    serie_prec = prec.groupby("fecha")["precio_usd_t"].mean().rename("Precio (USD/t)")
    panel = pd.concat([serie_prod, serie_capt], axis=1)
    if not panel.empty:
        fig = px.line(panel, x=panel.index, y=panel.columns.tolist(),
                      labels={"value": "Toneladas", "index": "Fecha"}, markers=True)
        st.plotly_chart(fig, width="stretch",
                        alt="Evolución mensual de la producción y la captura de anchoveta")
    else:
        st.info("Sin datos de producción ni captura para los filtros seleccionados.")

    col_a, col_b = st.columns(2)
    with col_a:
        if not serie_prec.empty:
            fig_precio = px.line(serie_prec.reset_index(), x="fecha", y="Precio (USD/t)",
                                 title="Precio de referencia", markers=True)
            st.plotly_chart(fig_precio, width="stretch",
                                alt="Serie mensual del precio de referencia de la harina")
        else:
            st.info("Sin datos de precio para los filtros seleccionados.")
    with col_b:
        if not prod.empty:
            anual = prod.assign(anio=prod["fecha"].dt.year).groupby("anio")["toneladas"].sum().reset_index()
            fig_anual = px.bar(anual, x="anio", y="toneladas", title="Producción por año")
            st.plotly_chart(fig_anual, width="stretch",
                            alt="Producción de harina por año")
        else:
            st.info("Sin datos de producción para los filtros seleccionados.")

    st.subheader("Zonas de captura de anchoveta")
    st.caption(
        "Mapa y evolución anual de la captura de anchoveta por zona, según los filtros "
        "de periodo y zonas seleccionados."
    )
    if not capt.empty:
        capt_m = capt.copy()
        if "recurso" in capt_m.columns:
            capt_m = capt_m[capt_m["recurso"].astype(str).str.lower().eq("anchoveta")]
        if capt_m.empty:
            capt_m = capt.copy()
        capt_m["fecha"] = pd.to_datetime(capt_m["fecha"], errors="coerce")
        capt_m = capt_m.dropna(subset=["fecha"])
        capt_m["anio"] = capt_m["fecha"].dt.year.astype(int)

        coords = {
            "norte-centro": (-9.0, -79.8),
            "norte centro": (-9.0, -79.8),
            "sur": (-16.5, -74.5),
            "nacional": (-10.5, -78.5),
            "norte": (-6.5, -80.5),
            "centro": (-11.5, -78.0),
            # Desembarque por departamento (BCRP / MINPRODUCE)
            "piura": (-5.2, -81.1),
            "la libertad": (-8.1, -79.0),
            "ancash": (-9.1, -78.6),
            "lima": (-12.05, -77.13),
            "ica": (-13.7, -76.2),
            "arequipa": (-16.9, -72.3),
            "moquegua": (-17.65, -71.34),
            "tumbes": (-3.57, -80.45),
            "tacna": (-18.01, -70.25),
        }

        zona_anio = (
            capt_m.groupby(["anio", "zona"], as_index=False)["toneladas"]
            .sum()
            .sort_values(["anio", "toneladas"], ascending=[True, False])
        )
        anios_disp = sorted(zona_anio["anio"].unique().tolist())

        if anios_disp:
            col_ctrl1, col_ctrl2 = st.columns([2, 1])
            with col_ctrl1:
                anio_mapa = st.select_slider(
                    "Año a visualizar en el mapa",
                    options=anios_disp,
                    value=anios_disp[-1],
                    key="anio_mapa_captura",
                )
            with col_ctrl2:
                modo_mapa = st.radio(
                    "Vista del mapa",
                    ["Por año", "Animación por años"],
                    key="modo_mapa_captura",
                )
        else:
            anio_mapa = None
            modo_mapa = "Por año"

        mapa_base = zona_anio.copy()
        zlow = mapa_base["zona"].astype(str).str.lower().str.strip()
        mapa_base["lat"] = zlow.map(lambda z: coords.get(z, (None, None))[0])
        mapa_base["lon"] = zlow.map(lambda z: coords.get(z, (None, None))[1])
        mapa_base["millones_t"] = mapa_base["toneladas"] / 1e6

        col_m1, col_m2 = st.columns([1.25, 1])
        with col_m1:
            geo = mapa_base.dropna(subset=["lat", "lon"]).copy()
            if geo.empty:
                st.info("No hay coordenadas definidas para las zonas seleccionadas.")
            else:
                fig_mapa = _figura_mapa(geo, anio_mapa, modo_mapa)
                st.plotly_chart(
                    fig_mapa,
                    width="stretch",
                    alt="Mapa de zonas de captura de anchoveta con cantidad por año",
                )

        with col_m2:
            fig_evo = px.line(
                zona_anio,
                x="anio",
                y="toneladas",
                color="zona",
                markers=True,
                labels={"anio": "Año", "toneladas": "Captura (t)", "zona": "Zona"},
                title="Evolución anual de la captura por zona",
            )
            fig_evo.update_layout(yaxis_tickformat="~s", legend_title_text="Zona", xaxis=dict(dtick=1))
            st.plotly_chart(
                fig_evo,
                width="stretch",
                alt="Evolución anual de la captura de anchoveta por zona",
            )

        st.markdown("**Cantidad de captura por zona y año (t)**")
        tabla_pivot = (
            zona_anio.pivot_table(index="anio", columns="zona", values="toneladas", aggfunc="sum", fill_value=0)
            .sort_index()
        )
        tabla_show = tabla_pivot.reset_index().rename(columns={"anio": "Año"})
        for c in tabla_pivot.columns:
            tabla_show[c] = tabla_pivot[c].round(0).values
        st.dataframe(tabla_show, width="stretch", hide_index=True)

        zonas_unicas = set(mapa_base["zona"].astype(str).str.lower().str.strip().dropna().unique())
        if zonas_unicas == {"nacional"}:
            st.caption(
                "Los datos actuales registran la captura de anchoveta a nivel **nacional** (sin desglose espacial Norte-Centro/Sur por año en la base). "
                "El mapa muestra la ubicación referencial y la cantidad nacional por cada año; al incorporar series por zona desagregada, cada zona aparecerá con sus valores anuales."
            )
        elif len(zonas_unicas) > 1:
            st.caption(
                "Zonas según desembarque de anchoveta por departamento (BCRP / Ministerio de la Producción). "
                "Actualizable con: `python loaders.py --solo-captura-zonas --desde 2015-01 --hasta AAAA-MM`."
            )
    else:
        st.info("Sin datos de captura para los filtros seleccionados.")

    datos_filtrados = {"produccion": prod, "precios": prec,
                       "exportaciones": expo, "captura": capt,
                       "enso": datos["enso"], "noticias": datos["noticias"]}

    st.subheader("Relación captura vs. exportaciones")
    serie = analysis.serie_consolidada(datos_filtrados)
    n_captura = int(serie["captura_t"].notna().sum())
    n_export = int(serie["exportado_t"].notna().sum())
    n_prod = int(serie["produccion_t"].notna().sum())
    mejor = analysis.mejor_rezago(datos_filtrados) if min(n_captura, n_export) >= 12 else None
    if mejor is not None:
        st.caption(
            f"Las exportaciones siguen a la captura con un rezago de "
            f"{abs(mejor['rezago'])} mes(es) (r = {mejor['correlacion']:.2f}, n = {mejor['n']})."
        )
        relacion = pd.DataFrame({
            f"captura_t-{abs(mejor['rezago'])}": serie["captura_t"].shift(mejor["rezago"]),
            "exportado_t": serie["exportado_t"],
        }).dropna()
        fig_disp = px.scatter(
            relacion, x=relacion.columns[0], y="exportado_t",
            labels={relacion.columns[0]: f"Captura de anchoveta (t) hace {abs(mejor['rezago'])} mes(es)",
                    "exportado_t": "Volumen exportado (t)"},
        )
        _linea_tendencia(fig_disp, relacion, relacion.columns[0], "exportado_t")
        st.plotly_chart(fig_disp, width="stretch",
                        alt="Relación entre la captura de anchoveta rezagada y el volumen exportado")

        fig_rezago = px.bar(
            analysis.correlacion_rezagada(datos_filtrados),
            x="rezago", y="correlacion",
            labels={"rezago": "Rezago de la captura (meses)", "correlacion": "Correlación con exportaciones"},
            title="Correlación captura-exportaciones por rezago",
        )
        st.plotly_chart(fig_rezago, width="stretch",
                        alt="Correlación entre la captura de anchoveta y las exportaciones según el rezago")
    else:
        st.info("Selecciona al menos una zona de captura y un país de destino con "
                "12 o más meses de datos para estimar la relación captura-exportaciones.")

    st.subheader("Cadena captura → producción → precio → exportación")
    variables_cadena = {
        "captura_t": "Captura (t)", "produccion_t": "Producción (t)",
        "exportado_t": "Exportación (t)", "precio_usd_t": "Precio (USD/t)",
    }
    panel_cadena = serie[list(variables_cadena)].dropna(how="all")
    if panel_cadena.dropna().shape[0] >= 12:
        base = panel_cadena.apply(lambda columna: columna.dropna().iloc[0])
        indice = (panel_cadena / base * 100).rename(columns=variables_cadena)
        fig_indice = px.line(
            indice.reset_index(), x="fecha", y=list(variables_cadena.values()),
            labels={"value": "Índice (primer mes = 100)", "fecha": "Fecha",
                    "variable": "Serie"},
            title="Las cuatro variables del sector, indexadas al primer mes",
            markers=True,
        )
        st.plotly_chart(fig_indice, width="stretch",
                        alt="Las cuatro variables del sector indexadas al primer mes")

        col_cad_a, col_cad_b = st.columns(2)
        with col_cad_a:
            correlaciones = panel_cadena.corr().rename(columns=variables_cadena,
                                                       index=variables_cadena)
            fig_corr = px.imshow(
                correlaciones.round(2), text_auto=True, aspect="auto",
                color_continuous_scale="RdBu_r", zmin=-1, zmax=1,
                title="Correlación entre las series del sector",
            )
            fig_corr.update_layout(coloraxis_colorbar_title="r")
            st.plotly_chart(fig_corr, width="stretch",
                            alt="Matriz de correlación entre captura, producción, precio y exportación")
        with col_cad_b:
            retrasos = analysis.correlaciones_captura(datos_filtrados)
            if not retrasos.empty:
                tabla_retrasos = retrasos.copy()
                tabla_retrasos.columns = ["Variable", "r contemporánea",
                                          "Mejor rezago (meses)", "r en el mejor rezago",
                                          "n"]
                st.dataframe(tabla_retrasos.round(2), width="stretch", hide_index=True,
                             alt="Mejor rezago de la captura para explicar cada variable del sector")
                st.caption(
                    "La captura de anchoveta antecede a la producción y a las "
                    "exportaciones (la harina se procesa y se embarca después de la "
                    "pesca); el precio reacciona en sentido inverso porque la menor "
                    "oferta lo empuja al alza."
                )
    else:
        st.info("Amplía el rango de fechas: se necesitan al menos 12 meses con datos "
                "de captura, producción, precio y exportación.")

    st.subheader("Destinos de exportación (Top 5 países)")
    por_pais = (expo.groupby("pais_destino", as_index=False)[["valor_usd", "volumen_t"]].sum()
                .sort_values("valor_usd", ascending=False))
    if len(por_pais) > 1:
        por_pais_plot = por_pais[~por_pais["pais_destino"].str.lower().eq("total")].copy()
    else:
        por_pais_plot = por_pais.copy()
    top5 = por_pais_plot.head(5).copy()
    solo_total = (len(top5) == 1 and str(top5.iloc[0]["pais_destino"]).lower() == "total") if not top5.empty else False
    if not top5.empty and not solo_total:
        total_val = por_pais_plot["valor_usd"].sum()
        if total_val > 0:
            top5["participacion_pct"] = top5["valor_usd"] / total_val * 100
        etiquetas = [f"{v/1e6:.1f}M" for v in top5["valor_usd"]]
        fig_pais = px.bar(
            top5, x="pais_destino", y="valor_usd", text=etiquetas,
            labels={"valor_usd": "Valor FOB exportado (USD)", "pais_destino": "País destino"},
            title="Top 5 países destino de la harina de pescado por valor FOB (periodo filtrado)",
        )
        fig_pais.update_traces(textposition="outside",
                               marker_color=["#1d4ed8", "#2563eb", "#3b82f6", "#60a5fa", "#93c5fd"][:len(top5)])
        fig_pais.update_layout(yaxis_tickformat="~s", uniformtext_minsize=8, uniformtext_mode="hide")
        st.plotly_chart(fig_pais, width="stretch",
                        alt="Top 5 países destino de las exportaciones de harina de pescado por valor FOB")

        tabla_top5 = top5[["pais_destino", "valor_usd", "volumen_t"]].copy()
        tabla_top5["Valor FOB (USD M)"] = (tabla_top5["valor_usd"] / 1e6).round(1)
        tabla_top5["Volumen (miles t)"] = (tabla_top5["volumen_t"] / 1e3).round(1)
        cols_show = ["pais_destino", "Valor FOB (USD M)", "Volumen (miles t)"]
        if "participacion_pct" in top5.columns:
            tabla_top5["Participación (%)"] = top5["participacion_pct"].round(1).values
            cols_show.append("Participación (%)")
        st.dataframe(
            tabla_top5[cols_show].rename(columns={"pais_destino": "País destino"}),
            width="stretch", hide_index=True,
            alt="Tabla del top 5 países destino por valor y volumen exportado",
        )

        csv_dir = DB_PATH.parent / "csv"
        ref_path = csv_dir / "exportaciones_paises_top5_ref.csv"
        agg_path = csv_dir / "exportaciones_total_bcrp.csv"
        distintos = [p_ for p_ in por_pais_plot["pais_destino"].dropna().unique().tolist() if str(p_).lower() != "total"]
        if ref_path.exists() and agg_path.exists() and len(distintos) > 1:
            st.caption(
                "Serie por país construida distribuyendo los totales mensuales oficiales (BCRP) "
                "según participaciones referenciales por año (PROMPERU/Comercio Exterior Pesquero, "
                "Oceana, ADEX/CIEN, USDA y estudios sectoriales). No sustituye un consolidado "
                "SUNAT oficial por destino. Para usar datos oficiales desagregados: "
                "`python loaders.py --exportaciones-csv ruta/exportaciones_sunat.csv`."
            )
    elif not top5.empty:
        fig_pais = px.bar(top5, x="pais_destino", y="valor_usd",
                          labels={"valor_usd": "Valor FOB exportado (USD)", "pais_destino": "País destino"},
                          title="Valor FOB exportado por destino")
        st.plotly_chart(fig_pais, width="stretch", alt="Valor exportado por país de destino")
        st.caption(
            "La serie actual está agregada (Total). Para ver el Top 5 de países destino, "
            "cargue la serie referencial incluida (`python loaders.py --paises-ref`) "
            "o un consolidado SUNAT desagregado (`python loaders.py --exportaciones-csv ruta.csv`)."
        )
    else:
        st.info("Sin datos de exportación para los filtros seleccionados.")

    st.subheader("Efecto del Fenómeno del Niño (ENSO)")
    periodo_pregunta = analysis.recortar_datos(datos, "2017-01-01", "2025-12-31")
    anual_pregunta = analysis.serie_anual_enso(periodo_pregunta)
    if len(anual_pregunta.dropna(subset=["oni", "captura_t"])) >= 3:
        ajuste_captura = analysis.ajuste_anual_enso(periodo_pregunta, "captura_t")
        ajuste_produccion = analysis.ajuste_anual_enso(periodo_pregunta, "produccion_t")
        with st.container(border=True):
            st.markdown(
                "#### ¿En qué medida las anomalías de temperatura del océano se relacionan "
                "con la captura y la producción? (2017–2025)"
            )
            st.write(
                f"Entre 2017 y 2025, las anomalías cálidas del Pacífico se asocian con "
                f"caídas de la captura de anchoveta y de la producción de harina: la "
                f"correlación anual es r = {ajuste_captura['r']:.2f} en ambos casos y "
                f"cada grado adicional del ONI se relaciona con ≈ "
                f"{abs(ajuste_captura['pendiente']) / 1e6:.1f} millones de toneladas menos "
                f"de anchoveta y ≈ {abs(ajuste_produccion['pendiente']) / 1e3:,.0f} t menos "
                f"de harina al año. El ONI explica cerca del "
                f"{ajuste_captura['r2'] * 100:.0f} % de la variación anual de la captura, "
                "por lo que es un factor relevante pero no el único: también inciden las "
                "cuotas y las suspensiones precautorias de pesca. El año 2023, con ONI "
                "positivo y captura excepcionalmente baja, es el caso más claro. La "
                "significancia estadística y el desglose por temporada de pesca se "
                "detallan en el bloque siguiente."
            )
            with st.container(horizontal=True):
                st.metric("Correlación ONI–captura (anual)",
                          f"{ajuste_captura['r']:.2f}", border=True)
                st.metric("Captura por +1 °C de ONI",
                          f"{ajuste_captura['pendiente']:,.0f} t/año", border=True)
                st.metric("Varianza explicada (captura)",
                          f"{ajuste_captura['r2'] * 100:.0f} %", border=True)
                st.metric("Producción por +1 °C de ONI",
                          f"{ajuste_produccion['pendiente']:,.0f} t/año", border=True)

            col_preg_a, col_preg_b = st.columns(2)
            with col_preg_a:
                puntos_pregunta = anual_pregunta.reset_index()
                fig_preg_captura = px.scatter(
                    puntos_pregunta, x="oni", y="captura_t", hover_data=["anio"],
                    labels={"oni": "ONI promedio del año (°C)",
                            "captura_t": "Captura anual (t)"},
                    title="Captura anual vs. ONI, 2017–2025",
                )
                _linea_tendencia(fig_preg_captura, puntos_pregunta, "oni", "captura_t")
                st.plotly_chart(fig_preg_captura, width="stretch",
                                alt="Dispersión de la captura anual frente al ONI promedio, 2017 a 2025")
            with col_preg_b:
                fig_preg_produccion = px.scatter(
                    puntos_pregunta, x="oni", y="produccion_t", hover_data=["anio"],
                    labels={"oni": "ONI promedio del año (°C)",
                            "produccion_t": "Producción anual (t)"},
                    title="Producción de harina vs. ONI, 2017–2025",
                )
                _linea_tendencia(fig_preg_produccion, puntos_pregunta, "oni", "produccion_t")
                st.plotly_chart(fig_preg_produccion, width="stretch",
                                alt="Dispersión de la producción anual de harina frente al ONI promedio, 2017 a 2025")
            st.caption(
                "La producción de harina se estima a partir de la captura (rendimiento del "
                "23 %), por eso su relación con el ONI es idéntica a la de la captura. "
                "Este bloque usa el periodo 2017–2025 completo (2026 queda fuera porque "
                "su serie de landings aún está en curso) e ignora los filtros de la barra "
                "lateral; las gráficas siguientes sí responden a esos filtros."
            )

    serie_enso = analysis.serie_enso(datos_filtrados)
    if serie_enso["oni"].notna().sum() < 12:
        st.info("No hay suficientes meses con índice ONI en el rango seleccionado "
                "para analizar el efecto del Fenómeno del Niño.")
    else:
        st.caption(
            "El índice ONI (Oceanic Niño Index, NOAA) mide la anomalía de temperatura "
            "del Pacífico ecuatorial: valores ≥ +0,5 °C indican El Niño y ≤ −0,5 °C, "
            "La Niña. La comparación entre fases se hace sobre la serie "
            "desestacionalizada (cada mes frente a su promedio histórico) para separar "
            "el efecto del mar del ciclo estacional de pesca."
        )
        comparativa = analysis.comparacion_fases(datos_filtrados)

        def valor_fase(fase: str, variable: str, columna: str) -> float | None:
            fila = comparativa[(comparativa["fase"] == fase)
                               & (comparativa["variable"] == variable)]
            if fila.empty or pd.isna(fila.iloc[0][columna]):
                return None
            return float(fila.iloc[0][columna])

        def con_formato(valor: float | None, formato: str, sufijo: str = "") -> str:
            return "sin dato" if valor is None else f"{valor:{formato}}{sufijo}"

        def delta_fase(valor: float | None) -> str:
            if valor is None:
                return "sin dato"
            return f"{valor:+.1f} % vs neutral (desestacionalizado)"

        with st.container(horizontal=True):
            st.metric("Captura en El Niño",
                      con_formato(valor_fase("El Niño", "Captura (t)", "promedio"), ",.0f", " t"),
                      delta_fase(valor_fase("El Niño", "Captura (t)", "var_vs_neutral")),
                      border=True)
            st.metric("Captura en La Niña",
                      con_formato(valor_fase("La Niña", "Captura (t)", "promedio"), ",.0f", " t"),
                      delta_fase(valor_fase("La Niña", "Captura (t)", "var_vs_neutral")),
                      border=True)
            st.metric("Exportación en El Niño",
                      con_formato(valor_fase("El Niño", "Exportación (t)", "promedio"), ",.0f", " t"),
                      delta_fase(valor_fase("El Niño", "Exportación (t)", "var_vs_neutral")),
                      border=True)
            st.metric("Precio en El Niño",
                      con_formato(valor_fase("El Niño", "Precio (USD/t)", "promedio"), ",.1f", " USD/t"),
                      delta_fase(valor_fase("El Niño", "Precio (USD/t)", "var_vs_neutral")),
                      border=True)

        ultimo_anio = int(serie_enso.index.max().year)
        ventana = st.segmented_control(
            "Ventana del análisis captura vs. ONI",
            ["Últimos 5 años", "Últimos 10 años", "Todo el periodo"],
            default="Últimos 10 años",
        )
        if ventana == "Últimos 5 años":
            desde_anio = ultimo_anio - 4
        elif ventana == "Últimos 10 años":
            desde_anio = ultimo_anio - 9
        else:
            desde_anio = int(serie_enso.index.min().year)
        serie_ventana = serie_enso[serie_enso.index.year >= desde_anio]

        figura_oni = make_subplots(specs=[[{"secondary_y": True}]])
        figura_oni.add_trace(
            go.Bar(x=serie_ventana.index, y=serie_ventana["captura_t"],
                   name="Captura (t)", marker_color="#2563eb"),
            secondary_y=False,
        )
        figura_oni.add_trace(
            go.Scatter(x=serie_ventana.index, y=serie_ventana["produccion_t"],
                       name="Producción (t)", line=dict(color="#16a34a")),
            secondary_y=False,
        )
        figura_oni.add_trace(
            go.Scatter(x=serie_ventana.index, y=serie_ventana["oni"],
                       name="ONI (°C)", line=dict(color="#dc2626", width=2)),
            secondary_y=True,
        )
        figura_oni.update_yaxes(title_text="Toneladas", secondary_y=False)
        figura_oni.update_yaxes(title_text="ONI (°C)", secondary_y=True)
        figura_oni.update_layout(
            title=f"Captura de anchoveta frente al Fenómeno del Niño ({ventana})",
            bargap=0.1,
            legend=dict(orientation="h", yanchor="bottom", y=1.02),
            shapes=[
                dict(type="line", xref="paper", x0=0, x1=1, yref="y2",
                     y0=0.5, y1=0.5, line=dict(color="#dc2626", dash="dot")),
                dict(type="line", xref="paper", x0=0, x1=1, yref="y2",
                     y0=-0.5, y1=-0.5, line=dict(color="#2563eb", dash="dot")),
            ],
            annotations=[
                dict(xref="paper", x=0, xanchor="left", yref="y2", y=0.5,
                     yshift=6, showarrow=False, text="Umbral El Niño (+0,5 °C)",
                     font=dict(color="#dc2626")),
                dict(xref="paper", x=0, xanchor="left", yref="y2", y=-0.5,
                     yshift=-6, showarrow=False, text="Umbral La Niña (−0,5 °C)",
                     font=dict(color="#2563eb")),
            ],
        )
        st.plotly_chart(figura_oni, width="stretch",
                        alt="Captura, producción y ONI mensual frente a los umbrales de El Niño y La Niña")

        col_enso_a, col_enso_b = st.columns(2)
        with col_enso_a:
            variacion_fases = comparativa[comparativa["fase"] != "Neutral"]
            if not variacion_fases.empty:
                fig_var = px.bar(
                    variacion_fases, x="variable", y="var_vs_neutral", color="fase",
                    barmode="group",
                    labels={"var_vs_neutral": "Variación vs. neutral (%)",
                            "variable": "", "fase": "Fase ENSO"},
                    title="Variación por fase (desestacionalizada)",
                )
                fig_var.add_hline(y=0, line_color="#6b7280", line_width=1)
                st.plotly_chart(fig_var, width="stretch",
                                alt="Variación desestacionalizada de cada variable del sector por fase ENSO")
        with col_enso_b:
            anual = analysis.serie_anual_enso(datos_filtrados)
            if len(anual) >= 6:
                puntos_anuales = anual.reset_index()
                fig_anual_enso = px.scatter(
                    puntos_anuales, x="oni", y="captura_t", hover_data=["anio"],
                    labels={"oni": "ONI promedio del año (°C)",
                            "captura_t": "Captura anual (t)"},
                    title="Captura anual frente al ONI promedio",
                )
                _linea_tendencia(fig_anual_enso, puntos_anuales, "oni", "captura_t")
                st.plotly_chart(fig_anual_enso, width="stretch",
                                alt="Dispersión de la captura anual frente al ONI promedio del año")

        correlaciones = analysis.correlaciones_anuales_enso(datos_filtrados)
        if not correlaciones.empty:
            tabla_corr = correlaciones.copy()
            tabla_corr["correlacion"] = tabla_corr["correlacion"].round(2)
            tabla_corr.columns = ["Variable", "Correlación con ONI (anual)", "Años"]
            col_tabla, col_texto = st.columns([1, 2])
            with col_tabla:
                st.dataframe(tabla_corr, width="stretch", hide_index=True,
                             alt="Correlación anual de cada variable del sector con el ONI")
            with col_texto:
                efecto_captura = valor_fase("El Niño", "Captura (t)", "var_vs_neutral")
                efecto_precio = valor_fase("El Niño", "Precio (USD/t)", "var_vs_neutral")
                meses_nino = valor_fase("El Niño", "Captura (t)", "meses")
                if None not in (efecto_captura, efecto_precio, meses_nino):
                    st.write(
                        f"En los {int(meses_nino)} meses con fase El Niño la captura queda "
                        f"en promedio {abs(efecto_captura):.1f} % por debajo de su patrón "
                        f"estacional y las exportaciones caen aún más, mientras el precio "
                        f"sube {efecto_precio:.1f} % por la menor oferta. La relación anual "
                        "confirma que a mayor calentamiento del mar, menor captura y menor "
                        "volumen exportado."
                    )
                else:
                    st.write(
                        "En el rango seleccionado no hay suficientes meses con fase "
                        "El Niño para cuantificar su efecto; amplía el rango de fechas."
                    )

        if st.checkbox("Ver correlación mensual por rezago (ONI vs. cada variable)",
                       key="ver_rezagos_enso"):
            rezagos_enso = analysis.correlacion_enso(datos_filtrados)
            if not rezagos_enso.empty:
                fig_rezago_enso = px.line(
                    rezagos_enso, x="rezago", y="correlacion", color="variable",
                    markers=True,
                    labels={"rezago": "Rezago del ONI (meses)",
                            "correlacion": "Correlación con la variable",
                            "variable": "Variable"},
                    title="La correlación cambia según el desfase entre el ONI y el sector",
                )
                fig_rezago_enso.add_hline(y=0, line_color="#6b7280", line_width=1)
                st.plotly_chart(fig_rezago_enso, width="stretch",
                                alt="Correlación del ONI rezagado con cada variable del sector")
            else:
                st.info("Sin datos suficientes para estimar correlaciones por rezago.")

    st.subheader("Comparativo 2015–2026: El Niño y el desembarque de anchoveta")
    st.caption(
        "Ventana fija 2015–2026: este bloque no responde a los filtros de la barra "
        "lateral. El desembarque corresponde al consumo industrial de anchoveta de la "
        "Zona Norte-Centro (BCRP, serie PN01848AM), que es la materia prima de la harina "
        "y el aceite de pescado. Las temporadas de pesca siguen las resoluciones de "
        "PRODUCE; cuando no hay resolución documentada se usa la ventana estándar de la "
        "norma (T1: 1-abr–31-jul, T2: 1-nov–31-ene) y se marca como estimada."
    )

    comparativo = analysis.comparativo_anual_enso(datos)
    temporadas = analysis.serie_temporadas(datos)
    if comparativo.empty or temporadas.empty:
        st.info("Sin datos suficientes para el comparativo ENSO–desembarque.")
    else:
        seccion_comparativo = st.segmented_control(
            "Sección del comparativo",
            ["Vista anual", "Temporadas de pesca", "Relación estadística"],
            default="Vista anual",
            key="seccion_comparativo",
            label_visibility="collapsed",
        )
        if seccion_comparativo is None:
            seccion_comparativo = "Vista anual"

        if seccion_comparativo == "Vista anual":
            base = st.segmented_control(
                "Base de comparación",
                ["Año calendario completo", "Periodo equivalente Ene–Jul"],
                default="Año calendario completo",
                help="El periodo equivalente limita a 2026 (y a cualquier año en curso) "
                     "a los mismos meses que los años completos, para no comparar "
                     "contra un año truncado.",
            )
            if base == "Periodo equivalente Ene–Jul":
                equivalente = analysis.desembarque_periodo_equivalente(
                    datos, list(range(1, 8)))
                anual_graf = equivalente.rename(
                    columns={"desembarque_t": "desembarque_t"})[
                    ["desembarque_t", "oni", "oni_max"]].copy()
                etiqueta_barra = "Desembarque Ene–Jul (t)"
                alcance = "enero–julio de cada año"
            else:
                anual_graf = comparativo[
                    ["captura_t", "oni", "oni_max", "mes_pico", "completo"]].rename(
                    columns={"captura_t": "desembarque_t"}).copy()
                etiqueta_barra = "Desembarque anual (t)"
                alcance = "año calendario completo"

            ultimo_anio = int(anual_graf.index.max())
            completo = anual_graf.get(
                "completo", pd.Series(True, index=anual_graf.index))
            en_curso = anual_graf.index == ultimo_anio
            colores = ["#f59e0b" if (not c or e) else "#2563eb"
                       for c, e in zip(completo, en_curso)]

            figura_anual = make_subplots(specs=[[{"secondary_y": True}]])
            figura_anual.add_trace(
                go.Bar(x=anual_graf.index, y=anual_graf["desembarque_t"],
                       name=etiqueta_barra, marker_color=colores),
                secondary_y=False,
            )
            figura_anual.add_trace(
                go.Scatter(x=anual_graf.index, y=anual_graf["oni_max"],
                           name="ONI máximo del año (°C)",
                           mode="lines+markers",
                           line=dict(color="#dc2626", width=2)),
                secondary_y=True,
            )
            figura_anual.add_trace(
                go.Scatter(x=anual_graf.index, y=anual_graf["oni"],
                           name="ONI promedio del año (°C)",
                           mode="lines+markers",
                           line=dict(color="#f97316", width=2, dash="dot")),
                secondary_y=True,
            )
            figura_anual.update_yaxes(title_text="Toneladas", secondary_y=False)
            figura_anual.update_yaxes(title_text="ONI (°C)", secondary_y=True)
            figura_anual.update_xaxes(
                title_text="Año",
                tickmode="linear", dtick=1,
            )
            figura_anual.update_layout(
                title=f"El Niño y el desembarque de anchoveta, 2015–2026 ({alcance})",
                bargap=0.15,
                legend=dict(orientation="h", yanchor="bottom", y=1.02),
                shapes=[
                    dict(type="line", xref="paper", x0=0, x1=1, yref="y2",
                         y0=0.5, y1=0.5, line=dict(color="#dc2626", dash="dot")),
                    dict(type="line", xref="paper", x0=0, x1=1, yref="y2",
                         y0=-0.5, y1=-0.5, line=dict(color="#2563eb", dash="dot")),
                ],
                annotations=[
                    dict(xref="paper", x=0, xanchor="left", yref="y2", y=0.5,
                         yshift=6, showarrow=False, text="Umbral El Niño (+0,5 °C)",
                         font=dict(color="#dc2626")),
                    dict(xref="paper", x=0, xanchor="left", yref="y2", y=-0.5,
                         yshift=-6, showarrow=False, text="Umbral La Niña (−0,5 °C)",
                         font=dict(color="#2563eb")),
                    dict(x=ultimo_anio, xref="x", y=1, yref="paper",
                         yanchor="bottom", showarrow=False,
                         text="ventana Ene–Jul completa" if base == "Periodo equivalente Ene–Jul"
                         else "año parcial",
                         font=dict(color="#b45309")),
                ],
            )
            st.plotly_chart(
                figura_anual, width="stretch",
                alt="Desembarque anual de anchoveta frente al ONI máximo y promedio "
                    "del año, entre 2015 y 2026",
            )

            tabla_anual = anual_graf.copy()
            tabla_anual.index.name = "Año"
            tabla_anual["Desembarque (Mt)"] = (
                tabla_anual["desembarque_t"] / 1e6).round(3)
            tabla_anual["Desembarque (t)"] = tabla_anual["desembarque_t"].round(0)
            tabla_anual["ONI promedio (°C)"] = tabla_anual["oni"].round(2)
            tabla_anual["ONI máximo (°C)"] = tabla_anual["oni_max"].round(2)
            if "mes_pico" in tabla_anual.columns:
                tabla_anual["Mes del pico"] = tabla_anual["mes_pico"]
            if base == "Periodo equivalente Ene–Jul":
                # La ventana Ene-Jul de 2026 si esta cubierta por los datos,
                # por lo que el ano en curso no impide la comparacion.
                tabla_anual["Estado"] = [
                    "completo" if c else "parcial"
                    for c in completo
                ]
            else:
                tabla_anual["Estado"] = [
                    "en curso" if e else ("completo" if c else "parcial")
                    for c, e in zip(completo, en_curso)
                ]
            columnas_anual = ["Desembarque (Mt)", "Desembarque (t)",
                              "ONI promedio (°C)", "ONI máximo (°C)"]
            if "mes_pico" in tabla_anual.columns:
                columnas_anual.insert(4, "Mes del pico")
            columnas_anual.append("Estado")
            st.dataframe(
                tabla_anual[columnas_anual].round(3), width="stretch",
                hide_index=False,
                alt="Tabla anual del desembarque de anchoveta y el ONI entre 2015 y 2026",
            )
            st.caption(
                "En ámbar, los años sin cobertura anual completa: 2026 registra "
                "desembarque hasta julio de 2026 y el ONI hasta agosto de 2026. En la "
                "base de año calendario completo su comparación es indicativa; en la "
                "base equivalente enero–julio la ventana está completa y sí es "
                "comparable. El pico de 2,59 °C de diciembre de 2015 y el de 2,50 °C "
                "de enero de 2016 son el mismo evento ENSO (2015–16), no dos picos "
                "distintos."
            )

        elif seccion_comparativo == "Temporadas de pesca":
            serie_mensual = analysis.serie_enso(datos).loc["2015-01-01":"2026-12-31"]
            calendario = analysis.calendario_temporadas(datos)
            figura_mensual = make_subplots(specs=[[{"secondary_y": True}]])
            figura_mensual.add_trace(
                go.Bar(x=serie_mensual.index, y=serie_mensual["captura_t"],
                       name="Desembarque mensual (t)", marker_color="#2563eb"),
                secondary_y=False,
            )
            figura_mensual.add_trace(
                go.Scatter(x=serie_mensual.index, y=serie_mensual["oni"],
                           name="ONI (°C)", mode="lines",
                           line=dict(color="#dc2626", width=2)),
                secondary_y=True,
            )
            for _, temporada in calendario.iterrows():
                if (temporada["fin"] < serie_mensual.index.min()
                        or temporada["inicio"] > serie_mensual.index.max()):
                    continue
                color = ("rgba(37, 99, 235, 0.10)" if temporada["temporada"] == 1
                         else "rgba(22, 163, 74, 0.12)")
                figura_mensual.add_vrect(
                    x0=temporada["inicio"], x1=temporada["fin"],
                    fillcolor=color, line_width=0, layer="below",
                )
            figura_mensual.add_trace(
                go.Bar(x=[None], y=[None], name="Temporada 1 (abr–jul)",
                       marker_color="rgba(37, 99, 235, 0.35)"),
                secondary_y=False,
            )
            figura_mensual.add_trace(
                go.Bar(x=[None], y=[None], name="Temporada 2 (nov–ene)",
                       marker_color="rgba(22, 163, 74, 0.40)"),
                secondary_y=False,
            )
            figura_mensual.update_yaxes(title_text="Toneladas", secondary_y=False)
            figura_mensual.update_yaxes(title_text="ONI (°C)", secondary_y=True)
            figura_mensual.update_xaxes(title_text="Mes")
            figura_mensual.update_layout(
                title="Desembarque mensual y ONI con las ventanas de pesca resaltadas",
                bargap=0.1,
                legend=dict(orientation="h", yanchor="bottom", y=1.02),
                shapes=[
                    dict(type="line", xref="paper", x0=0, x1=1, yref="y2",
                         y0=0.5, y1=0.5, line=dict(color="#dc2626", dash="dot")),
                    dict(type="line", xref="paper", x0=0, x1=1, yref="y2",
                         y0=-0.5, y1=-0.5, line=dict(color="#2563eb", dash="dot")),
                ],
            )
            st.plotly_chart(
                figura_mensual, width="stretch",
                alt="Serie mensual del desembarque de anchoveta y del ONI con las "
                    "temporadas de pesca resaltadas",
            )

            tabla_temporadas = temporadas.copy()
            tabla_temporadas["Inicio"] = tabla_temporadas["inicio"].dt.strftime("%d/%m/%Y")
            tabla_temporadas["Fin"] = tabla_temporadas["fin"].dt.strftime("%d/%m/%Y")
            tabla_temporadas["Desembarque (t)"] = tabla_temporadas["desembarque_t"].round(0)
            tabla_temporadas["% del año"] = tabla_temporadas["pct_del_ano"].round(1)
            tabla_temporadas["ONI medio (°C)"] = tabla_temporadas["oni_medio"].round(2)
            tabla_temporadas["ONI máximo (°C)"] = tabla_temporadas["oni_max"].round(2)
            tabla_temporadas["LMTCP (t)"] = tabla_temporadas["lmtcp_t"]
            tabla_temporadas["Avance de cuota (%)"] = tabla_temporadas["avance_cuota"]
            tabla_temporadas["Resolución"] = tabla_temporadas["resolucion"]
            tabla_temporadas["Ventana"] = [
                "oficial" if o else "estimada" for o in tabla_temporadas["oficial"]]
            columnas_temporadas = [
                "etiqueta", "Inicio", "Fin", "Desembarque (t)", "% del año",
                "ONI medio (°C)", "ONI máximo (°C)", "LMTCP (t)",
                "Avance de cuota (%)", "Resolución", "Ventana", "completa",
            ]
            st.dataframe(
                tabla_temporadas[columnas_temporadas].rename(
                    columns={"etiqueta": "Temporada", "completa": "Completa"}),
                width="stretch", hide_index=True,
                alt="Desembarque, ONI y cuota por temporada de pesca de anchoveta",
            )
            st.caption(
                "La primera temporada (abril–julio) concentra entre el 26 % y el 78 % "
                "del desembarque del año: coincide con el blooming costero, cuando la "
                "anchoveta se concentra cerca de la costa y es más capturable; la "
                "segunda (noviembre–enero) aporta el resto. La primera temporada de "
                "2026 sigue en curso (R.M. 085-2026-PRODUCE, del 9 de abril al 20 de "
                "agosto de 2026), por lo que su desembarque aún no es comparable con el "
                "de las temporadas cerradas."
            )

        elif seccion_comparativo == "Relación estadística":
            st.caption(
                "Correlación de Pearson entre el indicador ENSO y el desembarque. "
                "El p-valor indica si la relación es estadísticamente distinguishable "
                "del azar al 5 %; con menos de 10 años la potencia del test es baja, "
                "por lo que se reportan Pearson y Spearman (no paramétrica)."
            )

            def fila_prueba(ambito: str, indicador: str, tabla: pd.DataFrame,
                            x: str, y: str) -> dict:
                prueba = analysis.test_oni_desembarque(tabla, x=x, y=y)
                return {
                    "Ámbito": ambito,
                    "Indicador ENSO": indicador,
                    "n": prueba["n"],
                    "r (Pearson)": round(prueba["r"], 3),
                    "p": round(prueba["p_valor"], 3),
                    "ρ (Spearman)": round(prueba["r_spearman"], 3),
                    "p (Spearman)": round(prueba["p_spearman"], 3),
                    "Pendiente (t/°C)": round(prueba["pendiente"]),
                    "R²": round(prueba["r2"], 3),
                    "Significativo": "Sí" if prueba["significativo"] else "No",
                }

            anios_completos = comparativo[comparativo["completo"]]
            prueba_anual = anios_completos.loc[2017:2025]
            pruebas = [
                fila_prueba("Anual 2017–2025", "ONI promedio", prueba_anual,
                            "oni", "captura_t"),
                fila_prueba("Anual 2017–2025", "ONI máximo", prueba_anual,
                            "oni_max", "captura_t"),
                fila_prueba("Anual 2015–2025", "ONI promedio", anios_completos,
                            "oni", "captura_t"),
                fila_prueba("Anual 2015–2025", "ONI máximo", anios_completos,
                            "oni_max", "captura_t"),
            ]
            for temporada in (1, 2):
                ventana = temporadas[(temporadas["temporada"] == temporada)
                                     & temporadas["completa"]]
                pruebas.append(
                    fila_prueba(f"Temporada {temporada} 2015–2025", "ONI medio",
                                ventana, "oni_medio", "desembarque_t"))
                pruebas.append(
                    fila_prueba(f"Temporada {temporada} 2015–2025", "ONI máximo",
                                ventana, "oni_max", "desembarque_t"))
                ventana_1725 = ventana[ventana["anio"] >= 2017]
                pruebas.append(
                    fila_prueba(f"Temporada {temporada} 2017–2025", "ONI medio",
                                ventana_1725, "oni_medio", "desembarque_t"))
            equivalente_1725 = analysis.desembarque_periodo_equivalente(
                datos, list(range(1, 8))).loc[2017:2025]
            pruebas.append(
                fila_prueba("Ene–Jul 2017–2025", "ONI máximo", equivalente_1725,
                            "oni_max", "desembarque_t"))
            tabla_pruebas = pd.DataFrame(pruebas)
            st.dataframe(
                tabla_pruebas, width="stretch", hide_index=True,
                alt="Resultados de los tests de correlación entre el ONI y el "
                    "desembarque de anchoveta",
            )

            principal = analysis.test_oni_desembarque(prueba_anual, x="oni",
                                                       y="captura_t")
            if principal["n"] >= 3:
                puntos_anuales = prueba_anual.reset_index()
                figura_scatter = px.scatter(
                    puntos_anuales, x="oni", y="captura_t", hover_data=["anio"],
                    labels={"oni": "ONI promedio del año (°C)",
                            "captura_t": "Desembarque anual (t)"},
                    title="Desembarque anual vs. ONI promedio, 2017–2025",
                )
                _linea_tendencia(figura_scatter, puntos_anuales, "oni", "captura_t")
                figura_scatter.update_traces(
                    marker=dict(size=12, color="#2563eb", line=dict(width=1, color="white")))
                st.plotly_chart(
                    figura_scatter, width="stretch",
                    alt="Dispersión del desembarque anual frente al ONI promedio "
                        "con línea de regresión, 2017 a 2025",
                )
                veredicto = (
                    "la relación es estadísticamente significativa al 5 %"
                    if principal["significativo"]
                    else "la relación **no alcanza** significancia estadística al 5 %"
                )
                ventana_t1 = temporadas[(temporadas["temporada"] == 1)
                                        & temporadas["completa"]
                                        & (temporadas["anio"] >= 2017)]
                prueba_t1 = analysis.test_oni_desembarque(
                    ventana_t1, x="oni_medio", y="desembarque_t")
                if prueba_t1["significativo"]:
                    matiz = (
                        f"la evidencia es **concluyente en la primera temporada** "
                        f"(2017–2025: r = {prueba_t1['r']:.2f}, "
                        f"p = {prueba_t1['p_valor']:.3f}, R² = {prueba_t1['r2']:.2f}) "
                        f"e **indicativa en el resto** de los cortes"
                    )
                else:
                    matiz = "por lo que la evidencia es **indicativa y no concluyente**"
                st.markdown(
                    f"**Respuesta a la pregunta de investigación (2017–2025).** "
                    f"Entre 2017 y 2025 el ONI promedio anual y el desembarque de "
                    f"anchoveta muestran una correlación **negativa** de magnitud "
                    f"media (r = {principal['r']:.2f}, n = {principal['n']} años, "
                    f"p = {principal['p_valor']:.3f}; ρ de Spearman = "
                    f"{principal['r_spearman']:.2f}, p = {principal['p_spearman']:.3f}): "
                    f"los años más cálidos del Pacífico coinciden con menos desembarque. "
                    f"El signo es consistente en todos los subconjuntos evaluados "
                    f"(anual, por temporada y en base comparable); con el ONI anual el "
                    f"p-valor es {principal['p_valor']:.3f}, de modo que {veredicto}, "
                    f"pero {matiz}. "
                    f"El ONI explica ≈ {principal['r2'] * 100:.0f} % de la variación "
                    f"anual del desembarque y el coeficiente implica ≈ "
                    f"{abs(principal['pendiente']) / 1e6:.1f} Mt menos anchoveta por "
                    f"cada grado adicional de ONI. Con nueve observaciones el intervalo "
                    f"de confianza de la pendiente anual incluye el cero, de modo que no "
                    f"puede descartarse que el ONI no tenga efecto propio y que lo "
                    f"observado sea una asociación con las cuotas, las suspensiones "
                    f"precautorias y la concentración del recurso."
                )

            rezagos = analysis.correlacion_oni_desembarque_rezagada(datos)
            if not rezagos.empty:
                figura_rezagos = px.line(
                    rezagos, x="rezago", y="correlacion", markers=True,
                    labels={"rezago": "Rezago del ONI (meses)",
                            "correlacion": "Correlación con el desembarque"},
                    title="Correlación mensual ONI–desembarque por rezago",
                )
                figura_rezagos.add_hline(y=0, line_color="#6b7280", line_width=1)
                figura_rezagos.update_xaxes(dtick=2)
                st.plotly_chart(
                    figura_rezagos, width="stretch",
                    alt="Correlación entre el ONI rezagado y el desembarque mensual",
                )
                mejor_rezago = rezagos.loc[rezagos["correlacion"].abs().idxmax()]
                st.caption(
                    f"La correlación más fuerte aparece con un rezago de "
                    f"{int(mejor_rezago['rezago'])} mes(es) (r = "
                    f"{mejor_rezago['correlacion']:.2f}, p = {mejor_rezago['p_valor']:.3f}): "
                    "el efecto oceanográfico no es inmediato, lo que es coherente con el "
                    "tiempo de maduración del recurso y con el rezago entre la pesca y "
                    "el procesamiento."
                )

        with st.expander("Notas de método y limitaciones"):
            st.markdown(
                "- **ONI**: Oceanic Niño Index (NOAA CPC), tres meses móviles centrados "
                "en el mes; el valor de cada mes corresponde a la estación centrada en "
                "ese mes. El respaldo local (`data/oni_referencia.csv`) coincide con la "
                "serie oficial de NOAA.\n"
                "- **Desembarque**: serie BCRP PN01848AM, consumo industrial de "
                "anchoveta (harina y aceite). No es la captura total del sector.\n"
                "- **Temporadas**: ventanas de las resoluciones de PRODUCE; para 2015 "
                "T1 y 2018 T1 no se halló resolución y se usa la ventana estándar, "
                "marcada como estimada.\n"
                "- **2026**: los datos de desembarque llegan hasta julio de 2026 y el "
                "ONI hasta agosto de 2026. Por eso el año se marca como parcial y, en "
                "la vista comparable, se limita a enero–julio.\n"
                "- **Potencia estadística**: nueve observaciones anuales no permiten "
                "detectar efectos medianos; un p-valor alto aquí significa «no "
                "concluyente», no «no existe relación»."
            )

    st.subheader("El año 2020: cuarentena, temporadas y demanda")
    st.caption(
        "Ventana fija 2015-2026, independiente de los filtros de la barra lateral. "
        "El bloque separa dos canales que se confunden en 2020: el efecto oceanográfico "
        "(un ONI cálido retrasó la apertura de la primera temporada) y el efecto de la "
        "pandemia (caída de la demanda global y de la logística). La cuarentena nacional "
        "se decretó el 16 de marzo de 2020 y se levantó el 1 de julio de 2020."
    )

    pandemia = analysis.analisis_pandemia(datos)
    if not pandemia:
        st.info("Sin datos suficientes para el contraste del periodo de pandemia.")
    else:
        tabla_sem = pandemia["semestres"]
        tabla_base = pandemia["base"]
        tabla_precios = pandemia["precios"]

        seccion_pandemia = st.segmented_control(
            "Sección del análisis de 2020",
            ["Oferta: desembarque y calendario", "Demanda: precio y exportaciones",
             "Lectura y límites"],
            default="Oferta: desembarque y calendario",
            key="seccion_pandemia",
            label_visibility="collapsed",
        )
        if seccion_pandemia is None:
            seccion_pandemia = "Oferta: desembarque y calendario"

        if seccion_pandemia == "Oferta: desembarque y calendario":
            columnas_anio = tabla_sem.pivot(index="anio", columns="semestre",
                                            values="desembarque_t")
            columnas_anio = columnas_anio.reindex(
                [a for a in range(2015, 2026) if a in columnas_anio.index])
            figura_sem = go.Figure()
            for semestre, color in (("Ene-Jun", "#93c5fd"), ("Jul-Dic", "#1d4ed8")):
                if semestre not in columnas_anio.columns:
                    continue
                valores = columnas_anio[semestre]
                colores = ["#dc2626" if a == 2020 else color for a in valores.index]
                figura_sem.add_trace(go.Bar(
                    x=valores.index.astype(str), y=valores.values, name=semestre,
                    marker_color=colores,
                    hovertemplate="%{x}<br>" + semestre + ": %{y:,.0f} t<extra></extra>",
                ))
            figura_sem.add_vrect(
                x0="2019.5", x1="2020.5", fillcolor="rgba(220, 38, 38, 0.08)",
                line_width=0, layer="below",
            )
            figura_sem.update_layout(
                title="Desembarque semestral de anchoveta (2020 en rojo)",
                barmode="group",
                xaxis=dict(title="Año"),
                yaxis=dict(title="Toneladas"),
                legend=dict(orientation="h", yanchor="bottom", y=1.02),
            )
            st.plotly_chart(
                figura_sem, width="stretch",
                alt="Desembarque semestral de anchoveta entre 2015 y 2025 con el año "
                    "2020 resaltado",
            )

            tabla_apertura = pandemia["apertura"].copy()
            if not tabla_apertura.empty:
                tabla_apertura["Dia del año"] = tabla_apertura["inicio"].dt.dayofyear
                figura_apertura = go.Figure(go.Bar(
                    x=tabla_apertura["anio"].astype(str),
                    y=tabla_apertura["Dia del año"],
                    marker_color=["#dc2626" if a == 2020 else "#2563eb"
                                  for a in tabla_apertura["anio"]],
                    hovertemplate="%{x}<br>Apertura: día %{y} del año<extra></extra>",
                ))
                figura_apertura.add_hline(
                    y=tabla_apertura["Dia del año"].median(),
                    line_dash="dot", line_color="#6b7280",
                    annotation_text="mediana", annotation_position="top left")
                figura_apertura.update_layout(
                    title="Apertura de la primera temporada de pesca (día del año)",
                    xaxis=dict(title="Año"),
                    yaxis=dict(title="Días transcurridos desde el 1 de enero"),
                )
                st.plotly_chart(
                    figura_apertura, width="stretch",
                    alt="Fecha de apertura de la primera temporada de pesca de anchoveta "
                        "entre 2015 y 2026",
                )
                st.caption(
                    "La primera temporada de 2020 se abrió el 13 de mayo (R.M. "
                    "165-2020-PRODUCE), nueve días después que en 2019 y dentro del rango "
                    "habitual: 2023 (8 de junio) y 2016 (18 de junio) se abrieron más "
                    "tarde. El retraso se explica por el ONI cálido de los primeros meses "
                    "de 2020 (0,57 °C en marzo) y por la evaluación JJMA de IMARPE, no "
                    "por la cuarentena."
                )

            st.markdown("**Desembarque del primer semestre de cada año**")
            st.dataframe(
                tabla_sem.pivot(index="anio", columns="semestre",
                                values="desembarque_t").round(0),
                width="stretch",
                alt="Desembarque semestral de anchoveta por año en toneladas",
            )

        elif seccion_pandemia == "Demanda: precio y exportaciones":
            serie_precios = analysis.serie_enso(datos).loc["2018-01-01":"2022-12-31"]
            figura_precio = go.Figure()
            figura_precio.add_trace(go.Scatter(
                x=serie_precios.index, y=serie_precios["precio_usd_t"],
                name="Precio de la harina (USD/t)", mode="lines",
                line=dict(color="#d97706", width=2),
                hovertemplate="%{x|%b-%Y}<br>Precio: %{y:,.0f} USD/t<extra></extra>",
            ))
            figura_precio.add_vrect(
                x0="2020-03-16", x1="2020-07-01",
                fillcolor="rgba(220, 38, 38, 0.12)", line_width=0, layer="below",
                annotation_text="cuarentena nacional", annotation_position="top left",
            )
            figura_precio.update_layout(
                title="Precio de la harina durante la pandemia",
                xaxis=dict(title="Mes"),
                yaxis=dict(title="USD por tonelada"),
                legend=dict(orientation="h", yanchor="bottom", y=1.02),
            )
            st.plotly_chart(
                figura_precio, width="stretch",
                alt="Precio mensual de la harina de pescado entre 2018 y 2022 con el "
                    "periodo de cuarentena resaltado",
            )

            if not tabla_base.empty:
                filas_contraste = []
                for _, fila in tabla_base.iterrows():
                    semestre = fila["semestre"]
                    precios_sem = tabla_precios[tabla_precios["semestre"] == semestre]
                    precios_sem = precios_sem.iloc[0] if not precios_sem.empty else None
                    filas_contraste.append({
                        "Semestre": semestre,
                        "Desembarque 2020 (Mt)": round(fila["anio_2020"] / 1e6, 3),
                        "Base 2015-2019 (Mt)": round(fila["base_pre"] / 1e6, 3),
                        "Desvío vs. base": f"{fila['desvio_pre_pct']:+.1f} %",
                        "Precio 2020 (USD/t)":
                            round(precios_sem["precio_2020"]) if precios_sem is not None else None,
                        "Precio base (USD/t)":
                            round(precios_sem["precio_pre_prom"]) if precios_sem is not None else None,
                        "Desvío precio":
                            f"{precios_sem['desvio_precio_pct']:+.1f} %" if precios_sem is not None else None,
                        "Tasa de exportación 2020":
                            f"{precios_sem['tasa_2020']:.1f} %" if precios_sem is not None else None,
                        "Tasa de exportación base":
                            f"{precios_sem['tasa_pre_prom']:.1f} %" if precios_sem is not None else None,
                        "Valor exportado 2020 (M USD)":
                            round(precios_sem["valor_2020"] / 1e6) if precios_sem is not None else None,
                        "Desvío valor":
                            f"{precios_sem['desvio_valor_pct']:+.1f} %" if precios_sem is not None else None,
                    })
                st.dataframe(
                    pd.DataFrame(filas_contraste), width="stretch", hide_index=True,
                    alt="Contraste del primer y segundo semestre de 2020 contra la base "
                        "pre-pandemia 2015-2019",
                )

            anual_pandemia = pandemia["anual"].copy()
            anual_pandemia["Tasa de exportación (%)"] = (
                anual_pandemia["exportado_t"] / anual_pandemia["captura_t"] * 100)
            st.markdown(
                "**Indicadores anuales:** la tasa de exportación es la parte del "
                "desembarque que sale al mercado externo, y por eso sirve para separar "
                "la demanda del esfuerzo de pesca"
            )
            st.dataframe(
                anual_pandemia[["captura_t", "exportado_t",
                                "Tasa de exportación (%)", "precio_prom", "oni"]]
                .rename(columns={"captura_t": "Desembarque (t)",
                                 "exportado_t": "Exportado (t)",
                                 "precio_prom": "Precio medio (USD/t)",
                                 "oni": "ONI medio (°C)"})
                .round(2),
                width="stretch",
                alt="Desembarque, exportación, tasa de exportación, precio y ONI por año",
            )

        elif seccion_pandemia == "Lectura y límites":
            if not tabla_base.empty:
                fila_h1 = tabla_base[tabla_base["semestre"] == "Ene-Jun"]
                fila_h2 = tabla_base[tabla_base["semestre"] == "Jul-Dic"]
                precios_h1 = tabla_precios[tabla_precios["semestre"] == "Ene-Jun"]
                precios_h1 = precios_h1.iloc[0] if not precios_h1.empty else None
                precios_h2 = tabla_precios[tabla_precios["semestre"] == "Jul-Dic"]
                precios_h2 = precios_h2.iloc[0] if not precios_h2.empty else None
                h1 = fila_h1.iloc[0] if not fila_h1.empty else None
                h2 = fila_h2.iloc[0] if not fila_h2.empty else None

                st.markdown(
                    "**1. En el desembarque, 2020 no se aparta del patrón pesquero.**\n\n"
                    f"El primer semestre de 2020 cae {h1['desvio_pre_pct']:+.1f} % frente a "
                    f"la base pre-pandemia (2015-2019), pero el segundo semestre sube "
                    f"{h2['desvio_pre_pct']:+.1f} %. El perfil en V es el de un año con "
                    "cuota concentrada en el segundo semestre, no el de una actividad "
                    "detenida: la pesca no se paralizó, se reprogramó. El "
                    "desembarque anual de 2020 (4,32 Mt) está por encima de la media "
                    "2015-2019 (3,79 Mt)."
                )
                st.markdown(
                    "**2. La firma de la pandemia está en el precio y en el canal "
                    "exportador.**\n\n"
                    f"El primer semestre de 2020 el precio de la harina promedió "
                    f"{precios_h1['precio_2020']:,.0f} USD/t, un "
                    f"{precios_h1['desvio_precio_pct']:+.1f} % frente a la base "
                    f"pre-pandemia, y el valor exportado cayó "
                    f"{precios_h1['desvio_valor_pct']:+.1f} %. El dato decisivo es que "
                    "el precio **cayó pese a que el desembarque también cayó**: la "
                    "relación oferta-precio del sector funciona al revés (2023, con el "
                    "menor desembarque de la serie, registró el precio más alto), así "
                    "que un precio a la baja con oferta a la baja señala un choque de "
                    "demanda, no de oferta. El indicador más limpio es la tasa de "
                    f"exportación: pasó de {precios_h1['tasa_pre_prom']:.1f} % a "
                    f"{precios_h1['tasa_2020']:.1f} % del desembarque, es decir, se "
                    "exportó proporcionalmente mucho menos."
                )
                st.markdown(
                    "**3. El segundo semestre recupera volumen, no precio.**\n\n"
                    f"De julio a diciembre de 2020 el desembarque fue "
                    f"{h2['desvio_pre_pct']:+.1f} % respecto de la base, y el "
                    f"exportado {precios_h2['desvio_exportado_pct']:+.1f} %, pero el "
                    f"precio siguió por debajo de la base "
                    f"({precios_h2['desvio_precio_pct']:+.1f} %) y la tasa de "
                    f"exportación ({precios_h2['tasa_2020']:.1f} % frente a "
                    f"{precios_h2['tasa_pre_prom']:.1f} %) no se recuperó. La demanda "
                    "global, con China como principal mercado de destino, siguió "
                    "condicionada por la logística y la incertidumbre de la demanda."
                )

            st.warning(
                "**Límites de esta lectura.** El proyecto no incluye una serie de "
                "COVID-19 (casos, aislamientos, movilidad, PIB), de modo que no se "
                "estima un modelo causal del efecto pandemia: el contraste 2020 "
                "contra 2015-2019 es descriptivo y mezcla el efecto pandémico con el "
                "ciclo ENSO, el calendario de las temporadas y las cuotas. Además, la "
                "serie de desembarque es mensual agregada y no permite un diseño "
                "antes/después con grupo de control. Lo que sí sostiene la evidencia "
                "es la **dirección** de los tres indicadores (precio, tasa de "
                "exportación y valor), no una magnitud causal."
            )


    st.subheader("Pregunta central e investigaciones complementarias (2015-2026)")
    st.caption(
        "Ventana fija 2015-2026, independiente de los filtros laterales. Integra los ejes "
        "economico, climatico y comercial para responder la pregunta central. Las cifras "
        "monetarias usan valor FOB de exportacion y las brechas se interpretan como ingresos "
        "no generados frente a referencias comparables, no como perdidas contables auditadas."
    )
    st.markdown(
        "**Pregunta central:** ¿En que medida las variaciones oceanograficas y las "
        "restricciones de captura afectan la produccion de harina de pescado, las "
        "exportaciones y los ingresos economicos del sector pesquero peruano durante "
        "el periodo 2015-2026?"
    )

    try:
        respuesta_central = analysis.respuesta_pregunta_central(datos)
        eco = respuesta_central.get("economico", {})
        clim = respuesta_central.get("climatico", {})
        com = respuesta_central.get("comercial", {})
    except Exception as exc:
        st.warning(f"No fue posible construir el analisis integrado: {exc}")
        respuesta_central, eco, clim, com = {}, {}, {}, {}

    seccion_pregunta = st.segmented_control(
        "Sección de la pregunta central",
        ["Analisis economico", "Analisis climatico", "Analisis comercial",
         "Respuesta integrada"],
        default="Analisis economico",
        key="seccion_pregunta",
        label_visibility="collapsed",
    )
    if seccion_pregunta is None:
        seccion_pregunta = "Analisis economico"

    if seccion_pregunta == "Analisis economico":
        st.markdown("#### Cuanto dinero deja de generar Peru cuando disminuye la captura")
        resumen_eq = eco.get("resumen_ene_jul", {}) if isinstance(eco, dict) else {}
        if resumen_eq:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Valor FOB Ene-Jul 2026", _fmt_usd_m(resumen_eq.get("valor_usd")), border=True)
            brecha_ref = resumen_eq.get("ingreso_no_percibido_vs_referencia_usd")
            c2.metric(
                "Brecha vs ref. Ene-Jul 2017-2025",
                _fmt_usd_m(brecha_ref),
                delta=(f"-USD {brecha_ref/1e6:,.1f} M" if pd.notna(brecha_ref) and brecha_ref > 0 else None),
                border=True,
            )
            brecha_25 = resumen_eq.get("brecha_valor_vs_2025_usd")
            c3.metric(
                "Brecha vs Ene-Jul 2025",
                _fmt_usd_m(brecha_25),
                delta=(f"-USD {brecha_25/1e6:,.1f} M" if pd.notna(brecha_25) and brecha_25 > 0 else None),
                border=True,
            )
            brecha_cap = resumen_eq.get("brecha_captura_vs_referencia_t")
            c4.metric("Menor captura vs ref. Ene-Jul", _fmt_t(brecha_cap) if pd.notna(brecha_cap) else "sin dato", border=True)
            st.caption(
                "La brecha estima ingresos no generados comparando el valor FOB observado con la referencia "
                "promedio Ene-Jul 2017-2025 (y con Ene-Jul 2025). No es una perdida contable exacta."
            )

        comp_anual = eco.get("comparativo_anual", pd.DataFrame()) if isinstance(eco, dict) else pd.DataFrame()
        if not comp_anual.empty and "valor_usd" in comp_anual.columns:
            fig_eco = make_subplots(specs=[[{"secondary_y": True}]])
            fig_eco.add_trace(
                go.Bar(x=comp_anual["anio"], y=comp_anual["valor_usd"] / 1e6,
                       name="Valor FOB exportado (USD M)", marker_color="#2563eb", opacity=0.7),
                secondary_y=False,
            )
            if "ingreso_no_percibido_usd" in comp_anual.columns:
                fig_eco.add_trace(
                    go.Scatter(x=comp_anual["anio"], y=comp_anual["ingreso_no_percibido_usd"] / 1e6,
                               name="Ingreso no percibido vs referencia (USD M)",
                               mode="lines+markers", line=dict(color="#dc2626", width=3)),
                    secondary_y=True,
                )
            fig_eco.update_yaxes(title_text="Valor FOB (USD M)", secondary_y=False)
            fig_eco.update_yaxes(title_text="Brecha vs referencia (USD M)", secondary_y=True)
            fig_eco.update_layout(title="Ingresos por exportacion y brecha economica anual (ref. 2017-2025)",
                                  legend=dict(orientation="h", yanchor="bottom", y=1.02))
            st.plotly_chart(fig_eco, width="stretch",
                            alt="Valor FOB anual exportado e ingreso no percibido frente a la referencia historica")

            tabla_eco = comp_anual.copy()
            if "valor_usd" in tabla_eco.columns:
                tabla_eco["Valor FOB (USD M)"] = (tabla_eco["valor_usd"] / 1e6).round(1)
            if "ingreso_no_percibido_usd" in tabla_eco.columns:
                tabla_eco["Ingreso no percibido vs ref (USD M)"] = (tabla_eco["ingreso_no_percibido_usd"] / 1e6).round(1)
            if "brecha_captura_t" in tabla_eco.columns:
                tabla_eco["Brecha captura vs ref (t)"] = tabla_eco["brecha_captura_t"].round(0)
            cols_tbl = [c for c in ["anio", "fase_aprox", "oni_promedio", "captura_t", "produccion_t", "exportado_t",
                                    "Valor FOB (USD M)", "Brecha captura vs ref (t)", "Ingreso no percibido vs ref (USD M)"] if c in tabla_eco.columns]
            st.dataframe(
                tabla_eco[cols_tbl].rename(columns={
                    "anio": "Ano", "fase_aprox": "Fase aprox.", "oni_promedio": "ONI prom.",
                    "captura_t": "Captura (t)", "produccion_t": "Produccion (t)", "exportado_t": "Exportacion (t)",
                }).round(3),
                width="stretch", hide_index=True,
                alt="Comparativo anual economico: captura, produccion, exportacion e ingresos FOB",
            )

        comp_eq = eco.get("comparativo_ene_jul", pd.DataFrame()) if isinstance(eco, dict) else pd.DataFrame()
        if not comp_eq.empty and "valor_usd" in comp_eq.columns:
            fig_eq = px.bar(comp_eq, x="anio", y=comp_eq["valor_usd"] / 1e6,
                            labels={"anio": "Ano", "y": "Valor FOB Ene-Jul (USD M)"},
                            title="Valor FOB exportado en ventana comparable Ene-Jul")
            fig_eq.update_traces(marker_color=["#f59e0b" if int(a) == int(comp_eq["anio"].max()) else "#2563eb" for a in comp_eq["anio"]])
            st.plotly_chart(fig_eq, width="stretch", alt="Valor FOB Ene-Jul por ano en base comparable")

    elif seccion_pregunta == "Analisis climatico":
        st.markdown("#### Como se comportan las capturas durante El Nino, La Nina y condiciones neutrales")
        resumen_fases = clim.get("resumen_fases", pd.DataFrame()) if isinstance(clim, dict) else pd.DataFrame()
        if not resumen_fases.empty and "captura_promedio_t" in resumen_fases.columns:
            fig_fases = px.bar(
                resumen_fases, x="fase", y="captura_promedio_t", color="fase",
                color_discrete_map={"El Nino": "#dc2626", "La Nina": "#2563eb", "Neutral": "#6b7280"},
                labels={"fase": "Fase ENSO", "captura_promedio_t": "Captura mensual promedio (t)"},
                title="Captura mensual promedio por fase ENSO",
            )
            st.plotly_chart(fig_fases, width="stretch", alt="Captura mensual promedio por fase ENSO")

            tabla_f = resumen_fases.copy()
            for col in ["captura_promedio_t", "captura_mediana_t", "produccion_promedio_t", "exportado_promedio_t"]:
                if col in tabla_f.columns:
                    tabla_f[col] = tabla_f[col].round(0)
            if "precio_promedio_usd_t" in tabla_f.columns:
                tabla_f["precio_promedio_usd_t"] = tabla_f["precio_promedio_usd_t"].round(1)
            st.dataframe(
                tabla_f.rename(columns={
                    "fase": "Fase", "meses": "Meses", "captura_promedio_t": "Captura prom. (t)",
                    "captura_mediana_t": "Captura mediana (t)", "produccion_promedio_t": "Produccion prom. (t)",
                    "exportado_promedio_t": "Exportacion prom. (t)", "precio_promedio_usd_t": "Precio prom. (USD/t)",
                }),
                width="stretch", hide_index=True,
            )

        comp_des = clim.get("comparativa_desestacionalizada", pd.DataFrame()) if isinstance(clim, dict) else pd.DataFrame()
        if not comp_des.empty and {"fase", "variable", "var_vs_neutral"}.issubset(comp_des.columns):
            cap_des = comp_des[comp_des["variable"] == "Captura (t)"].copy()
            if not cap_des.empty:
                fig_des = px.bar(
                    cap_des, x="fase", y="var_vs_neutral", color="fase",
                    color_discrete_map={"El Nino": "#dc2626", "La Nina": "#2563eb", "Neutral": "#6b7280", "El Niño": "#dc2626", "La Niña": "#2563eb"},
                    labels={"fase": "Fase ENSO", "var_vs_neutral": "Variacion vs neutral (%)"},
                    title="Captura desestacionalizada: variacion relativa frente a fase neutral",
                )
                fig_des.add_hline(y=0, line_color="#374151")
                st.plotly_chart(fig_des, width="stretch", alt="Variacion desestacionalizada de la captura por fase ENSO")
                st.caption("La desestacionalizacion compara cada mes con su promedio historico del mismo mes calendario para aislar mejor el efecto climatico.")

        anual_f = clim.get("resumen_anual", pd.DataFrame()) if isinstance(clim, dict) else pd.DataFrame()
        if not anual_f.empty and {"oni", "captura_t", "fase_anual"}.issubset(anual_f.columns):
            fig_sc = px.scatter(
                anual_f, x="oni", y="captura_t", color="fase_anual", hover_data=["anio"],
                color_discrete_map={"El Nino": "#dc2626", "La Nina": "#2563eb", "Neutral": "#6b7280"},
                labels={"oni": "ONI promedio anual (C)", "captura_t": "Captura anual (t)", "fase_anual": "Fase"},
                title="Captura anual segun ONI y fase ENSO",
            )
            _linea_tendencia(fig_sc, anual_f, "oni", "captura_t",
                             color="#374151", grupo="fase_anual")
            st.plotly_chart(fig_sc, width="stretch", alt="Relacion anual entre ONI, fase ENSO y captura")

        temp_f = clim.get("resumen_temporadas", pd.DataFrame()) if isinstance(clim, dict) else pd.DataFrame()
        if not temp_f.empty and {"fase_temporada", "desembarque_t"}.issubset(temp_f.columns):
            base_temp = temp_f[temp_f.get("completa", True) == True] if "completa" in temp_f.columns else temp_f
            resumen_temp = base_temp.groupby("fase_temporada", as_index=False).agg(
                temporadas=("fase_temporada", "count"),
                desembarque_promedio_t=("desembarque_t", "mean"),
            )
            if not resumen_temp.empty:
                st.markdown("**Comportamiento por temporadas de pesca completas**")
                resumen_temp["desembarque_promedio_t"] = resumen_temp["desembarque_promedio_t"].round(0)
                st.dataframe(resumen_temp.rename(columns={
                    "fase_temporada": "Fase", "temporadas": "Temporadas", "desembarque_promedio_t": "Desembarque prom. (t)",
                }), width="stretch", hide_index=True)

    elif seccion_pregunta == "Analisis comercial":
        st.markdown("#### Como cambian los precios, las exportaciones y la dependencia del mercado chino")
        mensual = com.get("mensual", pd.DataFrame()) if isinstance(com, dict) else pd.DataFrame()
        if not mensual.empty and {"fecha", "precio_fob_usd_t", "valor_usd"}.issubset(mensual.columns):
            fig_com = make_subplots(specs=[[{"secondary_y": True}]])
            fig_com.add_trace(go.Scatter(x=mensual["fecha"], y=mensual["precio_fob_usd_t"], name="Precio FOB implicito (USD/t)", line=dict(color="#d97706", width=2)), secondary_y=False)
            fig_com.add_trace(go.Bar(x=mensual["fecha"], y=mensual["valor_usd"] / 1e6, name="Valor FOB (USD M)", marker_color="#2563eb", opacity=0.45), secondary_y=True)
            fig_com.update_yaxes(title_text="USD/t", secondary_y=False)
            fig_com.update_yaxes(title_text="USD millones", secondary_y=True)
            fig_com.update_layout(title="Precio FOB implicito y valor exportado mensual", legend=dict(orientation="h", yanchor="bottom", y=1.02))
            st.plotly_chart(fig_com, width="stretch", alt="Evolucion mensual del precio FOB implicito y valor exportado")

        if not mensual.empty and {"fecha", "volumen_t"}.issubset(mensual.columns):
            fig_vol = px.line(mensual, x="fecha", y=[c for c in ["volumen_t", "valor_usd"] if c in mensual.columns],
                              labels={"fecha": "Fecha", "value": "Valor", "variable": "Serie"},
                              title="Volumen y valor exportado en el tiempo")
            st.plotly_chart(fig_vol, width="stretch", alt="Series mensuales de volumen y valor exportado")

        por_fase_com = com.get("por_fase", pd.DataFrame()) if isinstance(com, dict) else pd.DataFrame()
        if not por_fase_com.empty:
            vals = [c for c in ["precio_usd_t", "valor_usd", "exportado_t"] if c in por_fase_com.columns]
            if vals:
                melt = por_fase_com.melt(id_vars=["fase_norm"], value_vars=vals, var_name="indicador", value_name="valor")
                fig_pf = px.bar(melt, x="fase_norm", y="valor", color="indicador", barmode="group",
                                labels={"fase_norm": "Fase ENSO", "valor": "Promedio mensual", "indicador": "Indicador"},
                                title="Indicadores comerciales promedio por fase ENSO")
                st.plotly_chart(fig_pf, width="stretch", alt="Precios y exportaciones promedio por fase ENSO")

        st.markdown("**Dependencia del mercado externo y mercado chino**")
        conc = com.get("concentracion", {}) if isinstance(com, dict) else {}
        destinos = com.get("destinos", pd.DataFrame()) if isinstance(com, dict) else pd.DataFrame()
        if conc.get("disponible"):
            m1, m2, m3 = st.columns(3)
            m1.metric("Principal destino", str(conc.get("principal_destino", "-")), border=True)
            part_principal = conc.get("principal_participacion_pct")
            m2.metric("Participacion principal", f"{part_principal:.1f} %" if pd.notna(part_principal) else "sin dato", border=True)
            china = conc.get("china_participacion_pct")
            m3.metric("Participacion de China", f"{china:.1f} %" if pd.notna(china) else "No identificada", border=True)
            if not destinos.empty and "participacion_valor_pct" in destinos.columns:
                fig_dest = px.bar(destinos.head(10), x="pais_destino", y="participacion_valor_pct",
                                  labels={"pais_destino": "Destino", "participacion_valor_pct": "% del valor FOB"},
                                  title="Concentracion de exportaciones por destino (top 10, valor FOB)")
                st.plotly_chart(fig_dest, width="stretch", alt="Participacion de los principales destinos en el valor exportado")
            st.caption(f"HHI de concentracion por valor FOB: {conc.get('hhi', float('nan')):.3f}. Un valor mayor indica mayor dependencia de pocos mercados.")
        else:
            st.info(conc.get("mensaje", "No hay informacion desagregada por pais destino."))
            st.caption(
                "Con la serie agregada actual se analizan precios, volumen y valor FOB. "
                "Para cuantificar la dependencia del mercado chino, carga exportaciones desagregadas "
                "por destino (SUNAT) con: `python3 loaders.py --sunat ruta/exportaciones.csv`."
            )

    elif seccion_pregunta == "Respuesta integrada":
        st.markdown("#### Respuesta integrada a la pregunta central")
        ajuste_cap = respuesta_central.get("ajuste_captura") if isinstance(respuesta_central, dict) else None
        ajuste_val = respuesta_central.get("ajuste_valor") if isinstance(respuesta_central, dict) else None
        conc = com.get("concentracion", {}) if isinstance(com, dict) else {}
        resumen_eq = eco.get("resumen_ene_jul", {}) if isinstance(eco, dict) else {}

        puntos = []
        if ajuste_cap:
            puntos.append(
                f"- **Variaciones oceanograficas y produccion:** cada +1 °C de ONI anual se asocia con ~{abs(ajuste_cap['pendiente']):,.0f} t "
                f"menos de captura (r={ajuste_cap['r']:.2f}, R²={ajuste_cap['r2']:.2f}), reduciendo la materia prima para harina y transmitiendo el efecto con rezagos a exportaciones."
            )
        if resumen_eq and pd.notna(resumen_eq.get("ingreso_no_percibido_vs_referencia_usd")) and float(resumen_eq.get("ingreso_no_percibido_vs_referencia_usd", 0)) > 0:
            puntos.append(
                f"- **Impacto economico:** en Ene-Jul 2026 el valor FOB exportado fue ~USD {float(resumen_eq['ingreso_no_percibido_vs_referencia_usd'])/1e6:,.1f} M "
                "menor que la referencia Ene-Jul 2017-2025, aproximando ingresos no generados por menor captura y restricciones precautorias."
            )
        if ajuste_val:
            puntos.append(
                f"- **Exportaciones e ingresos:** el ONI se relaciona con el valor FOB anual (r={ajuste_val['r']:.2f}); el precio puede subir por escasez, pero suele compensar solo parcialmente la caida del volumen."
            )
        if conc.get("disponible") and pd.notna(conc.get("china_participacion_pct")):
            puntos.append(f"- **Dependencia comercial:** China concentra {conc['china_participacion_pct']:.1f}% del valor exportado, amplificando la sensibilidad de los ingresos ante choques externos.")
        elif conc.get("disponible"):
            puntos.append(f"- **Dependencia comercial:** el principal destino concentra {conc.get('principal_participacion_pct', float('nan')):.1f}% del valor FOB, mostrando exposicion a la concentracion de mercados.")
        else:
            puntos.append("- **Dependencia comercial:** la serie actual permite analizar precios, volumen y valor FOB, pero la dependencia especifica del mercado chino requiere datos SUNAT desagregados por destino.")

        if puntos:
            st.markdown("\n".join(puntos))
        else:
            st.info("No hay datos suficientes para sintetizar la respuesta integrada.")

        st.success(
            "Sintesis: las variaciones oceanograficas (ENSO) y las restricciones de captura afectan la cadena "
            "captura → produccion de harina → exportaciones → ingresos FOB durante 2015-2026. Los episodios calidos y las "
            "medidas precautorias reducen la oferta; los precios tienden a subir, pero la contraccion del volumen suele dominar "
            "el resultado economico, con mayor vulnerabilidad cuando el comercio exterior esta concentrado."
        )


    st.subheader("Modelos de regresión lineal")
    filas = []
    if n_prod >= 8:
        modelo_1 = analysis.regresion_produccion_tiempo(datos_filtrados)
        filas.append(
            {"Modelo": "Producción ~ tiempo",
             "R²": round(modelo_1["r2"], 3), "MAE": round(modelo_1["mae"], 1),
             "RMSE": round(modelo_1["rmse"], 1)}
        )
    if min(n_captura, n_export) >= 15:
        rezago = mejor["rezago"] if mejor is not None else 2
        modelo_2 = analysis.regresion_exportaciones_captura(datos_filtrados, rezago=rezago)
        modelo_3 = analysis.regresion_exportaciones_multiple(datos_filtrados)
        filas.append(
            {"Modelo": f"Exportaciones ~ captura (rezago {rezago})",
             "R²": round(modelo_2["r2"], 3), "MAE": round(modelo_2["mae"], 1),
             "RMSE": round(modelo_2["rmse"], 1)}
        )
        filas.append(
            {"Modelo": "Exportaciones ~ captura (lags 1 y 2)",
             "R²": round(modelo_3["r2"], 3), "MAE": round(modelo_3["mae"], 1),
             "RMSE": round(modelo_3["rmse"], 1)}
        )
    if len(analysis.serie_anual_enso(datos_filtrados)) >= 6:
        modelo_enso = analysis.regresion_anual_enso(datos_filtrados, "captura_t")
        filas.append(
            {"Modelo": "Captura anual ~ ONI anual (El Niño)",
             "R²": round(modelo_enso["r2"], 3), "MAE": round(modelo_enso["mae"], 1),
             "RMSE": round(modelo_enso["rmse"], 1)}
        )
    if filas:
        st.dataframe(pd.DataFrame(filas), width="stretch", hide_index=True,
                     alt="Métricas de validación de los modelos de regresión lineal")
        st.caption(
            "La captura se rezaga porque la anchoveta se procesa y se embarca meses "
            "después de ser extraída; el modelo con rezagos explica mucho mejor las exportaciones. "
            "El modelo anual confirma que cada grado de calentamiento del mar (ONI) reduce la "
            "captura del año."
        )
    else:
        st.info("Amplía el rango de fechas o selecciona más categorías: se necesitan "
                "al menos 15 meses con datos de captura y exportación para entrenar los modelos.")

    with st.expander("Ver noticias recolectadas (web scraping)"):
        st.dataframe(datos["noticias"], width="stretch", hide_index=True,
                     alt="Noticias del sector recolectadas por web scraping")


if __name__ == "__main__":
    main()
