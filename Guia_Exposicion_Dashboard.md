# Guía de exposición — Dashboard "Harina de pescado en el Perú: la historia detrás de los datos"

> Documento de apoyo para la sustentación del **Proyecto Final de Análisis de Datos**.
> Para **cada punto del dashboard** se entrega: (1) qué muestra la pantalla, (2) un
> **guion de narración** listo para exponer y (3) una **ficha técnica** con la
> metodología, el lenguaje, las librerías y las funciones de código que lo sostienen.

---

## 0. Datos generales de la exposición

| Elemento | Detalle |
|---|---|
| Título | Harina de pescado en el Perú: la historia detrás de los datos |
| Caso | Caída del sector pesquero peruano en 2026 (−33,15 % del sector; −70,51 % en captura de anchoveta vs. 2025) |
| Tipo de repositorio | **Híbrido**: datos abiertos oficiales (API/CSV) + datos no estructurados de web scraping |
| Producto | Dashboard interactivo en **Streamlit** con 3 modos: **Historia**, **Explorar**, **Método** |
| Pregunta de investigación | ¿En qué medida las anomalías de temperatura oceánica (El Niño/ENSO) se relacionan con la captura de anchoveta y la producción de harina en el Perú durante 2017–2025? |
| Integrantes | Alejandro Rengifo · José Mauricio Quintero · Jorge Mario Tabares |
| Duración sugerida | 12–15 min (7–9 min de Historia + 4–5 min de Método/Explorar + cierre) |

**Idea central que hay que dejar clara:** el proyecto **no** dice "El Niño causó la caída".
Dice que **el océano explica parte** de la caída, que **la cadena productiva tiene memoria
(rezagos)** y que **la evidencia estadística es consistente en signo pero limitada en potencia**
con pocos años de datos. Esa honestidad metodológica es un punto a favor ante el jurado.

---

## 1. Ficha técnica global del proyecto

### 1.1 Lenguaje y entorno

| Aspecto | Detalle |
|---|---|
| Lenguaje | **Python** (probado en 3.14; declarado compatible desde 3.10) |
| Entorno | Entorno virtual `.venv` (aislamiento de dependencias) |
| Interfaz web | **Streamlit** (`python -m streamlit run app.py`) |
| Lanzador | `iniciar_dashboard.bat` (Windows → WSL) |
| Base de datos | **SQLite** (`data/harina_pescado.db`), biblioteca estándar `sqlite3` |

### 1.2 Librerías utilizadas (con versión instalada y para qué sirve cada una)

| Librería | Versión | Rol en el proyecto |
|---|---|---|
| **pandas** | 3.1.1 | Manipulación tabular, series de tiempo, `groupby`, `pivot`, `shift` (rezagos), correlaciones |
| **numpy** | 2.5.4 | Operaciones numéricas, `linspace` para las rectas de regresión, desviación estándar de residuos |
| **plotly** (`express`, `graph_objects`, `subplots`) | 7.1.0 | Todas las visualizaciones interactivas (líneas, barras, dispersión con `trendline="ols"`, doble eje, mapas de calor, bandas de confianza) |
| **streamlit** | 1.67.0 | Framework de la app: widgets (`metric`, `segmented_control`, `slider`, `tabs`, `expander`), estado de sesión, `st.session_state` |
| **scikit-learn** | 1.9.1 | Modelos de **regresión lineal** (`LinearRegression`), partición `train_test_split` y métricas (`r2_score`, `mean_absolute_error`, `mean_squared_error`) |
| **scipy** | 1.18.1 | Inferencia estadística: `linregress` (pendiente, p-valor), `pearsonr`, `spearmanr`, distribución `t` para intervalos de confianza |
| **statsmodels** | 0.15.0 | Soporte econométrico disponible en el stack |
| **requests** | 2.34.2 | Descarga de la API del **BCRP** y del índice **ONI** de la NOAA |
| **beautifulsoup4** | 4.15.0 | Parseo de HTML del **web scraping** estático |
| **lxml** | 6.1.3 | Parser rápido de HTML/XML usado por BeautifulSoup |
| **selenium** | 4.52.0 | Scraping de páginas dinámicas (JavaScript) con Chrome |
| **sqlite3** (stdlib) | — | Persistencia del repositorio en SQLite |

### 1.3 Arquitectura de datos (repositorio híbrido)

```
Fuentes                    Pipeline                          Producto
─────────────────────────────────────────────────────────────────────────
BCRPData (API)  ┐
NOAA CPC (ONI)  │   loaders.py    ┌──────────────┐
PRODUCE/IMARPE  ├─► (descarga)  ─► │  SQLite      │ ─► analysis.py ─► app.py
SUNAT (CSV)     │   scraper.py    │ 7 tablas     │    (EDA +          (Streamlit
Portales web    ┘   (scraping)    │ normalizadas │     modelos)        + Plotly)
                                   └──────────────┘
                                          │
                                   export_csv.py ─► data/csv/*.csv
```

**Las 7 tablas del repositorio y su llave primaria:**

| Tabla | Contenido | Llave primaria |
|---|---|---|
| `captura` | Desembarque de anchoveta por zona | `(fecha, recurso, zona)` |
| `produccion` | Producción (estimada) de harina | `(fecha, producto)` |
| `precios` | Precios de harina/aceite (US$/t) | `(fecha, producto, fuente)` |
| `exportaciones` | Volumen y valor FOB por país | `(fecha, producto, pais_destino)` |
| `enso` | Índice ONI mensual | `(fecha)` |
| `temporadas_pesca` | Calendario de temporadas, LMTCP, cuota | `(anio, temporada)` |
| `noticias` | Noticias/comunicados del sector | `(fecha, fuente, titulo)` |

**Llaves comunes de integración:** `fecha`, `producto` y `pais_destino`.
**Archivos clave:** `database.py` (esquema/upsert/lectura), `loaders.py` (datos abiertos),
`scraper.py` (web scraping ético), `analysis.py` (EDA y modelos), `app.py` (dashboard).

### 1.4 Metodología en 6 pasos (pipeline)

1. **Extracción** — descarga de datasets oficiales (API BCRP, NOAA) y web scraping.
2. **Almacenamiento** — consolidación en **SQLite** con 7 tablas normalizadas.
3. **Integración y limpieza** — unión por llaves comunes; manejo de nulos y unidades.
4. **Análisis exploratorio (EDA)** — series de tiempo, variaciones y correlaciones.
5. **Modelamiento** — **regresión lineal** con validación entrenamiento/prueba.
6. **Visualización** — dashboard interactivo con 3 modos y un modo presentación.

### 1.5 Decisiones metodológicas transversales (frase clave para el jurado)

- **ONI**: media móvil de 3 meses centrada; ≥ +0,5 °C = El Niño, ≤ −0,5 °C = La Niña.
- **Desembarque**: serie BCRP `PN01848AM`, consumo industrial de anchoveta (no captura total del sector).
- **Producción**: **estimada** = captura × `RENDIMIENTO_HARINA` (23 %), porque no hay serie mensual directa de producción de harina.
- **2026 parcial**: el desembarque llega a julio y el ONI a agosto → toda comparación usa **enero–julio**.
- **Temporadas**: ventanas de resoluciones de PRODUCE; 2015 T1 y 2018 T1 sin resolución → ventana estándar marcada *estimada*.
- **Potencia estadística**: 9 observaciones anuales → un p-valor alto significa "no concluyente", no "no existe relación".

---

## 2. Recorrido sugerido de la exposición

| Min | Modo | Qué exponer |
|---|---|---|
| 0–1 | — | Contexto: caída de 2026 y pregunta de investigación |
| 1–7 | **Historia** | Las 5 escenas (el corazón de la narrativa) |
| 7–10 | **Explorar** | ENSO, comparativo 2015–2026, año 2020 y modelos |
| 10–13 | **Método** | Fuentes, pipeline, librerías, límites y glosario |
| 13–15 | — | Conclusiones y Q&A |

**Recomendación operativa:** activar **Modo presentación** y navegar con **PageDown/PageUp**
para no mostrar menús de Streamlit al público.

---

# BLOQUE A — MODO HISTORIA (5 escenas)

El modo **Historia** es un recorrido guiado. Cada escena tiene **un mensaje, un gráfico y
una interacción**. Se navega con el selector, los botones o PageUp/PageDown.

---

## Escena 1 · El desplome

**Mensaje:** *La captura cayó 73 % entre enero–julio de 2026 y el mismo periodo de 2025, y arrastró la producción.*

**Qué se ve en pantalla:** 4 tarjetas KPI (Captura, Producción, Exportación, Precio) con su
variación vs. Ene–Jul 2025, un gráfico de líneas mensual 2024/2025/2026 y un mensaje destacado.

### Narración (guion oral)

> "Empecemos por el golpe. Entre enero y julio de 2026 el Perú desembarcó alrededor de
> 0,8 millones de toneladas de anchoveta, un 73 % menos que en el mismo periodo de 2025.
> Como la harina se produce a partir de la anchoveta, la producción cayó en la misma
> proporción. Pero fíjense en algo contraintuitivo: el precio **subió** cerca de 20 %.
> Cuando cae la oferta y el precio sube, estamos ante un choque de oferta. La causa está
> en la suspensión precautoria de la pesca (R.M. 00162-2026-PRODUCE) y en las condiciones
> cálidas del mar. Las siguientes escenas separan esas dos causas y las consecuencias."

### Ficha técnica

| Aspecto | Detalle |
|---|---|
| Datos usados | `serie_consolidada()` → columnas `captura_t`, `produccion_t`, `exportado_t`, `precio_usd_t` |
| Ventana | **Ene–Jul de 2026 vs. Ene–Jul de 2025** (comparación válida porque 2026 llega a julio) |
| Cálculo | Función `_periodo()`: suma de Ene–Jul (promedio si es precio); `_variacion()` = (actual/base − 1)·100 |
| Visualización | `plotly.express.line` con `color="Año"` (2024 gris, 2025 azul, 2026 rojo), `hovermode="x unified"` |
| Interacción | `st.segmented_control` para cambiar la variable (Captura/Producción/Exportación/Precio) |
| Widgets | `st.metric(..., border=True, chart_data=...)` (sparkline en cada KPI) |
| Funciones de código | `_escena_1()` (app.py), `analysis.serie_consolidada()` |
| Librerías | pandas (resample/sumas), plotly.express, streamlit |

---

## Escena 2 · El océano

**Mensaje:** *El ONI explica parte de la caída (R² ≈ 0,22 en 2017–2025), no toda.*

**Qué se ve en pantalla:** dispersión **desembarque anual vs. ONI** con recta de regresión,
4 métricas (r, R², pendiente, p-valor), un mensaje interpretativo y un pie con el resultado
de la primera temporada de pesca.

### Narración (guion oral)

> "Aquí entra el océano. El índice ONI mide cuán cálida está el agua del Pacífico ecuatorial.
> Si graficamos el desembarque anual contra el ONI promedio del año, vemos una relación
> **negativa**: a más calor, menos anchoveta. Cada grado adicional de ONI se asocia con
> cerca de un millón de toneladas menos al año, y el R² es aproximadamente 0,22: el océano
> explica alrededor de un quinto de la variación. Es un factor **relevante pero no único**;
> también pesan las cuotas y las suspensiones. Con nueve años el p-valor no alcanza el 5 %,
> así que hablamos de una relación **consistente pero no concluyente** a nivel anual. Sin
> embargo, si miramos solo la **primera temporada de pesca** —abril a julio, la de mayor
> volumen— la relación sí es estadísticamente significativa (r ≈ −0,72, p ≈ 0,03)."

### Ficha técnica

| Aspecto | Detalle |
|---|---|
| Datos usados | `comparativo_anual_enso()` (agrega por año y calcula ONI promedio y máximo) |
| Variable X | ONI promedio **o** máximo del año (selector) |
| Variable Y | Desembarque anual de anchoveta (t) |
| Ventanas | 2015–2025 **o** 2017–2025 (selector); solo años **completos** |
| Estadística | `analysis.test_oni_desembarque()`: `scipy.stats.linregress` (pendiente, p-valor) + `pearsonr` |
| Visualización | `px.scatter(trendline="ols")` + anotaciones de los años 2015 y 2023 |
| Sub-análisis | Primera temporada (T1, abr–jul) 2017–2025 con `serie_temporadas()` |
| Librerías | scipy (inferencia), plotly.express, streamlit |
| Funciones | `_escena_2()`, `analysis.comparativo_anual_enso`, `analysis.test_oni_desembarque`, `analysis.serie_temporadas` |

---

## Escena 3 · La cadena

**Mensaje:** *La captura de hace 2 meses explica cerca de dos tercios de las exportaciones (r ≈ 0,72, R² ≈ 0,65).*

**Qué se ve en pantalla:** un **deslizador de rezago (0–6 meses)**, dispersión exportaciones vs.
captura rezagada con recta, 4 métricas (r, R², MAE, n) y un expander con la correlación por
cada rezago.

### Narración (guion oral)

> "Ahora conectemos la pesca con la exportación. La anchoveta no se exporta el mismo mes:
> se procesa y se embarca después. Por eso, si comparamos captura y exportaciones **del
> mismo mes**, la correlación es débil e incluso negativa. Pero cuando desplazamos la
> captura dos meses hacia atrás, aparece la relación: r ≈ 0,72 y el modelo explica cerca
> de dos tercios de las exportaciones. Muevan el deslizador y verán cómo la correlación
> sube hasta los dos meses y luego baja. Ese rezago de dos meses es la **memoria** de la
> cadena productiva, y es la base del modelo que usamos después para proyectar."

### Ficha técnica

| Aspecto | Detalle |
|---|---|
| Datos usados | `serie_consolidada()`; se aplica `serie["captura_t"].shift(rezago)` |
| Rezago | Deslizador `st.slider` de 0 a 6 meses (por defecto 2) |
| Modelo | `analysis.regresion_exportaciones_captura(datos, rezago)` |
| Métricas | r (correlación), R² (modelo con validación), MAE, número de observaciones |
| Comparación | Correlación contemporánea calculada con `correlaciones_captura()` |
| Visualización | `px.scatter(trendline="ols")` + `px.bar` de correlación por rezago |
| Librerías | pandas (`shift`), scikit-learn (modelo), plotly, streamlit |
| Funciones | `_escena_3()`, `analysis.regresion_exportaciones_captura`, `analysis.correlacion_rezagada`, `analysis.correlaciones_captura` |

---

## Escena 4 · El año 2020

**Mensaje:** *La pandemia se ve en el precio y en la tasa de exportación, no en el desembarque.*

**Qué se ve en pantalla:** 4 KPI de 2020 vs. 2015–2019, un selector de indicador
(desembarque semestral / precio / tasa de exportación) y una advertencia de "límite de la lectura".

### Narración (guion oral)

> "2020 es un laboratorio natural: cuarentena nacional del 16 de marzo al 1 de julio.
> ¿Se detuvo la pesca? **No.** El primer semestre cayó 25 %, pero el segundo **subió 92 %**:
> el perfil en V muestra que la actividad se reprogramó, no se paralizó. La firma de la
> pandemia está en otro lado: el precio cayó 11 % **aunque la oferta también cayó**, y la
> tasa de exportación —qué parte del desembarque sale al exterior— pasó de 24 % a 14 %.
> Eso es un **choque de demanda**, no de oferta. Ojo: este contraste es descriptivo, mezcla
> el efecto pandemia con el ciclo ENSO y las cuotas; no es un modelo causal."

### Ficha técnica

| Aspecto | Detalle |
|---|---|
| Datos usados | `analysis.analisis_pandemia(datos)` (semestres, base pre-pandemia, precios, aperturas, anual) |
| Base de comparación | **2015–2019** (pre-pandemia) y, alternativamente, 2021–2024 |
| Indicadores | Desembarque semestral; precio de la harina; **tasa de exportación** = exportado/desembarque |
| Visualización | Barras agrupadas (`go.Bar`) con 2020 en rojo; línea de precio con `add_vrect` de la cuarentena |
| Interacción | `st.segmented_control` con 3 indicadores |
| Librerías | pandas (pivot, agrupación semestral), plotly.graph_objects, streamlit |
| Funciones | `_escena_4()`, `analysis.analisis_pandemia`, `analysis.serie_enso` |

---

## Escena 5 · ¿Y ahora? (simulador)

**Mensaje:** *Simulador de escenario: ONI, cuotas y precio → captura, producción, exportación e ingreso.*

**Qué se ve en pantalla:** 3 deslizadores (ONI anual, factor de cuotas/suspensiones, precio),
4 métricas de resultado y un gráfico con la recta histórica, una **banda ±2σ** y una estrella
con el escenario.

### Narración (guion oral)

> "Cerramos con una herramienta para decidir. El simulador toma la relación histórica entre
> el ONI y la captura, y la combina con las cuotas, el precio y el modelo de exportación
> rezagada. Por ejemplo: si el próximo año tenemos un ONI de +1,8 °C —un Niño fuerte— y
> operamos al 60 % de lo normal, el modelo proyecta cerca de 0,8 millones de toneladas de
> anchoveta, unas 190 mil toneladas de harina y un ingreso exportador bastante menor.
> La banda gris es la incertidumbre: como el ONI solo explica ~22 % de la variación,
> esto es un **escenario de sensibilidad**, no un pronóstico oficial."

### Ficha técnica

| Aspecto | Detalle |
|---|---|
| Base del modelo | `test_oni_desembarque()` (2017–2025): captura = intercepto + pendiente·ONI |
| Producción | captura × 0,23 (`RENDIMIENTO_HARINA`) |
| Exportación | `regresion_exportaciones_captura(rezago=2)` aplicada a la captura mensual |
| Ingreso | exportación estimada × precio elegido |
| Incertidumbre | Banda **±2σ** con σ = desviación estándar de los residuos del ajuste |
| Visualización | `px.scatter` + `go.Scatter` con `fill="toself"` (banda) + marcador estrella |
| Interacción | 3 `st.slider` (ONI, factor de cuota %, precio USD/t) |
| Librerías | numpy (`linspace`), pandas, scikit-learn, plotly, streamlit |
| Funciones | `_escena_5()`, `analysis.test_oni_desembarque`, `analysis.regresion_exportaciones_captura`, `analysis.serie_anual_enso` |

---

# BLOQUE B — MODO EXPLORAR

El modo **Explorar** conserva el dashboard completo con **filtros laterales** que afectan a
las secciones generales. Los bloques **ENSO**, **Comparativo 2015–2026** y **2020** usan
**ventanas fijas** e independientes de los filtros (lo indican en su propio texto).

## Filtros laterales (barra lateral)

**Narración:** "Todos los filtros están en la barra izquierda: rango de fechas, producto,
zona de captura y país de destino. Al moverlos, las tarjetas, el resumen ejecutivo y las
series se recalculan en vivo."

**Ficha técnica:** `st.sidebar.date_input`, `st.sidebar.multiselect` para
`producto`/`zona`/`pais_destino`; filtrado con `pandas` (`isin`, `between`).

---

## Punto B1 · KPIs

**Narración:** "Arriba vemos los cuatro indicadores clave del periodo filtrado: producción,
precio, exportación y captura, con su variación."

**Ficha técnica:** `analysis.kpis()` calcula último valor y variación interanual;
se muestran con `st.metric` en 4 columnas.

---

## Punto B2 · Resumen ejecutivo

**Narración:** "El resumen ejecutivo no está escrito a mano: se **genera a partir de los
datos**. Cambia si cambian los filtros."

**Ficha técnica:** `analysis.resumen_ejecutivo()` devuelve una lista de frases construidas
con los KPIs, el mejor rezago y la comparación por fases ENSO. Se renderiza con `st.write`.

---

## Punto B3 · Evolución temporal

**Narración:** "Tres vistas de la evolución: producción y captura en líneas, precio de
referencia y producción agregada por año."

**Ficha técnica:** agrupación por `fecha` con `groupby().sum()/mean()`; `px.line` y `px.bar`.

---

## Punto B4 · Relación captura vs. exportaciones

**Narración:** "Aquí el sistema detecta automáticamente el **mejor rezago** y lo explica."

**Ficha técnica:** `analysis.mejor_rezago()` (requiere ≥12 meses) + `px.scatter(trendline="ols")`
+ barras de correlación por rezago (`correlacion_rezagada`).

---

## Punto B5 · Cadena captura → producción → precio → exportación

**Narración:** "Indexamos las cuatro series a un mismo origen (=100) para compararlas en
una sola gráfica, mostramos la **matriz de correlación** y la tabla de retrasos que confirma
que la captura **antecede** a la producción y a la exportación, mientras el precio reacciona
al revés."

**Ficha técnica:** normalización `columna/base·100`; `panel.corr()` con `px.imshow`
(escala `RdBu_r`); tabla `analysis.correlaciones_captura()`.

---

## Punto B6 · Destinos de exportación

**Narración:** "El valor exportado por país de destino: China es el principal mercado."

**Ficha técnica:** `expo.groupby("pais_destino")["valor_usd"].sum()`; `px.bar` ordenado.

---

## Punto B7 · Efecto del Fenómeno del Niño (ENSO)

**Mensaje:** responde explícitamente la pregunta de investigación para 2017–2025.

**Narración:** "Este bloque responde la pregunta del proyecto. Entre 2017 y 2025 la
correlación anual entre ONI y captura es r ≈ −0,47; cada grado de ONI equivale a ~1 Mt
menos de anchoveta y ~234 mil t menos de harina al año; el ONI explica ~22 % de la variación.
La serie desestacionalizada muestra que en meses de El Niño la captura cae y el precio sube.
En la primera temporada de pesca la relación sí es significativa (R² ≈ 0,52)."

**Ficha técnica:**

| Aspecto | Detalle |
|---|---|
| Ajuste anual | `analysis.ajuste_anual_enso()` (captura y producción) |
| Comparación por fases | `analysis.comparacion_fases()` sobre serie **desestacionalizada** |
| Correlación mensual por rezago | `analysis.correlacion_enso()` (expander) |
| Ventana del gráfico | selector Últimos 5/10 años/Todo el periodo |
| Visualización | Doble eje (`make_subplots`): barras de captura + líneas de producción y ONI con umbrales ±0,5 °C |
| Librerías | pandas (desestacionalización), scipy, plotly, streamlit |
| Funciones | `analysis.serie_enso`, `comparacion_fases`, `serie_anual_enso`, `correlaciones_anuales_enso`, `ajuste_anual_enso`, `correlacion_enso` |

---

## Punto B8 · Comparativo 2015–2026 (El Niño y el desembarque) — 3 pestañas

**Narración (intro):** "Ventana fija 2015–2026. Cruzamos el ONI con el desembarque de
anchoveta y con las temporadas de pesca oficiales."

### Pestaña "Vista anual"
**Narración:** "Barras del desembarque anual y líneas del ONI máximo y promedio. Un
selector cambia la base: año completo o periodo equivalente enero–julio, para no comparar
2026 contra años truncados. En ámbar, los años sin cobertura completa."
**Técnica:** `make_subplots` doble eje; `comparativo_anual_enso()` y
`desembarque_periodo_equivalente()`; umbrales ±0,5 °C.

### Pestaña "Temporadas de pesca"
**Narración:** "El desembarque mensual con cada ventana de pesca sombreada: azul la primera
temporada (abr–jul), verde la segunda (nov–ene). La primera concentra entre 26 % y 78 % del
desembarque del año —el *blooming* costero— y la tabla muestra ONI, LMTCP, avance de cuota
y resolución."
**Técnica:** `serie_temporadas()` y `calendario_temporadas()`; `add_vrect` por temporada.

### Pestaña "Relación estadística"
**Narración:** "Aquí está el rigor: una tabla con Pearson y Spearman para cada subconjunto
(anual, por temporada y en base enero–julio). El signo negativo es **consistente en todos
los cortes**, pero solo la primera temporada 2017–2025 alcanza significancia (r = −0,72,
p = 0,029). Con 9–11 años la potencia es baja."
**Técnica:** `test_oni_desembarque()` con `pearsonr`, `spearmanr` y `linregress`;
`correlacion_oni_desembarque_rezagada()` para el rezago mensual (máximo en +1 mes).

---

## Punto B9 · El año 2020 (cuarentena, temporadas y demanda) — 3 pestañas

**Narración (intro):** "Bloque propio, ventana fija 2015–2026, que separa dos canales: el
oceanográfico (ONI cálido que retrasó la apertura de la primera temporada) y el de la
pandemia (caída de la demanda y la logística)."

### Pestaña "Oferta: desembarque y calendario"
**Narración:** "El desembarque semestral con 2020 en rojo y la fecha de apertura de la
primera temporada de cada año. 2020 abrió el 13 de mayo, dentro del rango habitual: el
retraso se explica por el ONI cálido de marzo, no por la cuarentena."

### Pestaña "Demanda: precio y exportaciones"
**Narración:** "El precio durante la pandemia con el periodo de cuarentena sombreado, la
tabla de contraste semestral vs. 2015–2019 y los indicadores anuales. El precio cayó pese a
que la oferta también cayó: choque de demanda."

### Pestaña "Lectura y límites"
**Narración:** "Tres conclusiones: (1) en desembarque, 2020 no se aparta del patrón pesquero
—perfil en V—; (2) la firma de la pandemia está en el precio y en la tasa de exportación;
(3) el segundo semestre recupera volumen, no precio. Y el límite: es descriptivo, no causal."

**Técnica:** `analysis.analisis_pandemia()`; tablas `pivot`; barras con color condicional;
`add_vrect` y `add_hline` (mediana de aperturas).

---

## Punto B9b · Pregunta central e investigaciones complementarias (2015–2026)

**Ubicación:** modo **Explorar**, sección “Pregunta central e investigaciones complementarias (2015–2026)” (ventana fija, independiente de filtros), antes de Modelos.

**Narración:** "Para responder la pregunta central integramos tres ejes: económico (cuánto ingreso FOB deja de generarse cuando cae la captura, con brechas vs. referencias comparables como proxy de ingresos no generados), climático (capturas por El Niño/La Niña/Neutral con desestacionalización, serie anual y temporadas) y comercial (precio FOB implícito, volumen, valor y concentración por destino; la dependencia específica de China requiere datos SUNAT desagregados). La pestaña de respuesta integrada sintetiza la cadena captura → producción → exportaciones → ingresos."

**Ficha técnica:**

| Aspecto | Detalle |
|---|---|
| Funciones | `analysis.analisis_economico()`, `analisis_climatico()`, `analisis_comercial()`, `respuesta_pregunta_central()` |
| UI | 4 pestañas (Económico, Climático, Comercial, Respuesta integrada) con métricas, Plotly (barras/líneas/dispersión/doble eje) y tablas |
| Interpretación | Brechas FOB = ingresos no generados frente a referencia (no pérdida contable auditada ni causalidad única) |
| Límite de datos | Con `exportaciones` agregadas (`pais_destino=Total`) no se cuantifica China; requiere `loaders.py --sunat` con desglose por país |


## Punto B10 · Modelos de regresión lineal

**Narración:** "La tabla final resume los modelos con sus métricas de validación: R², MAE y
RMSE sobre una partición entrenamiento/prueba. El de producción ~ tiempo, los dos de
exportaciones ~ captura (uno y dos rezagos) y el anual de captura ~ ONI. Ojo: el R² de
validación no es el cuadrado de la correlación del gráfico; mide la capacidad de predecir
fuera de la muestra."

**Ficha técnica:**

| Modelo | Dependiente | Predictores | Implementación |
|---|---|---|---|
| 1 | Producción de harina | Tiempo (índice) | `regresion_produccion_tiempo()` |
| 2 | Volumen exportado | Captura rezagada (lag 2) | `regresion_exportaciones_captura()` |
| 3 | Volumen exportado | Captura lags 1 y 2 | `regresion_exportaciones_multiple()` |
| 4 | Captura anual | ONI promedio del año | `regresion_anual_enso()` |

- **Algoritmo:** `sklearn.linear_model.LinearRegression` (mínimos cuadrados ordinarios).
- **Validación:** `train_test_split(test_size=0.2, random_state=42, shuffle=False)`
  (sin mezclar, porque son series de tiempo).
- **Métricas:** `r2_score`, `mean_absolute_error`, `mean_squared_error` (→ RMSE).
- **Requisitos mínimos de datos:** ≥8 obs. (modelo 1), ≥15 (modelos 2 y 3), ≥6 años (modelo 4).

---

## Punto B11 · Noticias (web scraping)

**Narración:** "Y no solo números: el repositorio también guarda **noticias y comunicados**
extraídos de portales del sector con web scraping ético."

**Ficha técnica:** `scraper.py` con `requests` + `BeautifulSoup(lxml)` y, para páginas
dinámicas, `selenium`. Respeta `robots.txt` (`can_fetch`), se identifica con un
`User-Agent` propio y limita la frecuencia. Datos en la tabla `noticias`, mostrados con
`st.dataframe` dentro de un `st.expander`.

---

# BLOQUE C — MODO MÉTODO

## Punto C1 · Fuentes

**Narración:** "Documentamos de dónde sale cada dato: PRODUCE/IMARPE, BCRP, NOAA, INEI y
SUNAT para datos abiertos, y portales especializados para scraping."

**Técnica:** tabla `pandas` renderizada con `st.dataframe`.

## Punto C2 · Pipeline

**Narración:** "Los seis pasos: extracción, almacenamiento en SQLite, integración y limpieza,
análisis exploratorio, modelamiento y visualización."

**Técnica:** los 6 pasos descritos en 1.4; se corresponden con `loaders.py`/`scraper.py` →
`database.py` → `analysis.py` → `app.py`.

## Punto C3 · Modelos

**Narración:** "La misma tabla de modelos con su variable dependiente y predictores, más la
nota de que el R² de validación no es el cuadrado de la correlación."

**Técnica:** ver Punto B10.

## Punto C4 · Decisiones metodológicas

**Narración:** "Aquí explicamos cada decisión que un jurado podría cuestionar: qué es el
ONI, qué significa desembarque, cómo se trató 2026, por qué 2020 es descriptivo y qué
implica tener pocos años de datos."

**Técnica:** ver 1.5. Puntos: ONI (±0,5 °C), desembarque = consumo industrial,
temporadas estimadas, 2026 parcial, 2020 no causal, potencia estadística.

## Punto C5 · Glosario

**Narración:** "Un glosario para que cualquier lector entienda los términos: ONI, ENSO,
LMTCP, desembarque, rezago y R²."

**Técnica:** tabla `pandas` con término y significado.

## Punto C6 · Descargar datos

**Narración:** "Y para que el análisis sea **reproducible**, cualquier tabla del repositorio
se descarga en CSV desde el propio dashboard."

**Técnica:** `st.selectbox` + `st.download_button` con `df.to_csv(index=False).encode("utf-8")`.
El módulo `export_csv.py` (`exportar_todo`) genera además los CSV planos en `data/csv/`.

---

# BLOQUE D — MODO PRESENTACIÓN

**Narración:** "Activamos el modo presentación para proyectar sin mostrar los controles de
Streamlit: texto más grande, barra lateral oculta y navegación con PageDown/PageUp."

**Técnica:** `_param_presentacion()` lee `?presentacion=1`; `_css_presentacion()` inyecta CSS
con `st.html`; `shortcut="PageDown"/"PageUp"` en los botones de escena; `st.session_state`
mantiene el estado.

---

# 3. Cierre y conclusiones (guion)

> "Para resumir: construimos un **repositorio híbrido** que combina datos abiertos oficiales
> con web scraping, lo consolidamos en **SQLite** y lo convertimos en un **dashboard
> interactivo** en Python con Streamlit y Plotly. Los datos cuentan una historia clara: en
> 2026 la captura de anchoveta se desplomó, el océano explica **parte** de esa caída, la
> cadena productiva tiene un **rezago de dos meses** entre pesca y exportación, y en 2020 la
> pandemia dejó su firma en el **precio y la demanda**, no en el desembarque. La evidencia es
> **consistente en signo** y metodológicamente honesta sobre sus **límites**: con pocos años
> no podemos hablar de causalidad, pero sí de un factor relevante y, en la primera temporada,
> estadísticamente significativo."

---

# 4. Preguntas frecuentes del jurado (Q&A)

| Pregunta probable | Respuesta breve |
|---|---|
| ¿Por qué no concluyen causalidad? | Es un estudio observacional con 9 años; el p-valor anual no es significativo y 2020 mezcla pandemia, ENSO y cuotas. |
| ¿De dónde sale la producción si no hay serie? | Se **estima** con la captura y un rendimiento del 23 % (`RENDIMIENTO_HARINA`); está documentado en el dashboard. |
| ¿Por qué comparar 2026 solo Ene–Jul? | Porque la serie de desembarque llega a julio de 2026; comparar contra años completos sería sesgado. |
| ¿Qué aporta el web scraping? | Noticias y comunicados del sector (datos no estructurados), con scraping ético (robots.txt, User-Agent, rate limiting). |
| ¿Por qué el R² del gráfico no coincide con el del modelo? | El gráfico reporta r² de correlación; el modelo reporta R² de **validación** fuera de muestra. |
| ¿Cómo garantizan reproducibilidad? | Pipeline modular (`loaders`→`database`→`analysis`→`app`), `requirements.txt` y descarga de CSV desde el dashboard. |
| ¿Por qué rezago de 2 meses? | Porque la anchoveta se procesa y se embarca después de la pesca; el óptimo empírico de correlación está en 2 meses. |

---

*Documento generado como apoyo de sustentación. Los valores citados provienen de la
documentación y el código del proyecto (`README.md`, `app.py`, `analysis.py`).*
