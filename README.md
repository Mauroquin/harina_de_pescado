# Harina de pescado en el Perú: la historia detrás de los datos

Proyecto final de Análisis de Datos. Construye un **repositorio híbrido** que combina
datos abiertos oficiales con datos no estructurados extraídos de la web mediante
*web scraping*, y los presenta en un **dashboard interactivo** para la toma de decisiones.

El caso de estudio es la fuerte caída del sector pesquero peruano en 2026:
una reducción de **33,15 %** del sector y de **70,51 %** en la captura de anchoveta
respecto a 2025, asociada a condiciones oceanográficas cálidas y a la suspensión
precautoria de la pesca (Resolución Ministerial N.º 00162-2026-PRODUCE).


## Pregunta central e investigaciones complementarias

**Pregunta central**

> ¿En qué medida las variaciones oceanográficas y las restricciones de captura afectan la producción de harina de pescado, las exportaciones y los ingresos económicos del sector pesquero peruano durante el periodo 2015–2026?

Para responderla, el proyecto integra tres investigaciones:

- **Análisis económico:** estima cuánto dinero deja de generar el sector exportador cuando disminuye la captura. Usa valor FOB como proxy de ingresos y calcula brechas frente a referencias comparables (promedio 2017–2025 y ventana equivalente Ene–Jul), interpretadas como **ingresos no generados** (no pérdidas contables auditadas).
- **Análisis climático:** caracteriza capturas en fases **El Niño, La Niña y Neutral** (ONI NOAA CPC, ±0,5 °C) con comparación desestacionalizada, anual y por temporadas de pesca.
- **Análisis comercial:** analiza precios (FOB implícito), volumen y valor exportado por fase ENSO y dependencia por destinos. Incluye serie por país **referencial** `data/csv/exportaciones_paises_top5_ref.csv` (Top 5 + Otros, 2015–2026; totales mensuales BCRP distribuidos con participaciones anuales de fuentes públicas) cargada en BD para graficar el **Top 5 de países destino** y estimar concentración/China; recarga con `python loaders.py --paises-ref`. Para análisis oficial por destino, usar consolidado SUNAT desagregado: `python loaders.py --exportaciones-csv ruta.csv` o `--sunat` (reemplaza `exportaciones`).


## Integrantes

- Alejandro Rengifo
- José Mauricio Quintero
- Jorge Mario Tabares

---

## Estructura del repositorio

```
proyecto_final/
├── app.py             # Dashboard interactivo (Streamlit)
├── analysis.py        # EDA, correlaciones y modelos de regresión lineal
├── database.py        # Esquema SQLite, carga y extracción de datos
├── loaders.py         # Carga de datos abiertos oficiales (BCRP, SUNAT)
├── scraper.py         # Web scraping (BeautifulSoup + Selenium)
├── export_csv.py      # Exporta las tablas del repositorio a CSV planos
├── requirements.txt   # Dependencias del proyecto
├── iniciar_dashboard.bat  # Lanzador del dashboard en Windows (doble clic)
├── data/
│   ├── harina_pescado.db   # Base de datos SQLite (se genera automáticamente)
│   ├── oni_referencia.csv  # Respaldo local del índice ONI (NOAA)
│   └── csv/                # Copia tabular de los datos utilizados (un CSV por tabla)
├── captura.csv
├── produccion.csv
├── precios.csv
├── exportaciones.csv
├── enso.csv
├── temporadas_pesca.csv
├── noticias.csv
└── oni_referencia.csv

```

### Descripción de los módulos

| Módulo | Rol | Funciones principales |
|---|---|---|
| `database.py` | Capa de acceso a datos | `init_db`, `upsert_dataframe`, `read_table`, `seed_demo_data`, `vaciar_tablas` |
| `loaders.py` | Datos abiertos oficiales | `descargar_bcrp`, `cargar_precios`, `cargar_captura`, `cargar_exportaciones`, `cargar_enso`, `cargar_temporadas_pesca`, `cargar_todo_bcrp`, `cargar_sunat_exportaciones`, CLI `--paises-ref`/`--exportaciones-csv` |
| `scraper.py` | Extracción web | `can_fetch` (robots.txt), `fetch_html`, `fetch_html_selenium`, `scrape_noticias` |
| `export_csv.py` | Exportación tabular | `exportar_tabla`, `copiar_oni_referencia`, `exportar_todo` |
| `analysis.py` | Análisis y modelos | Consolidación, KPIs, correlaciones/rezagos, ENSO y temporadas, **`analisis_economico`, `analisis_climatico`, `analisis_comercial`, `respuesta_pregunta_central`**, `resumen_ejecutivo`, regresiones y pruebas estadísticas |
| `app.py` | Interfaz | Dashboard con tres modos: **Historia** (5 escenas guiadas), **Explorar** (KPIs, filtros dinámicos, **pregunta central** con análisis económico/climático/comercial integrado 2015–2026, gráfica/tabla **Top 5 países destino**, análisis ENSO, comparativo por temporadas, contraste 2020, modelos y resumen ejecutivo) y **Método** (fuentes, pipeline, modelos, límites, glosario y descarga de datos) |

---

## Requisitos

- Python 3.10 o superior
- Navegador Chrome (solo si se usa `fetch_html_selenium`)

## Instalación

```bash
pip install -r requirements.txt
```

## Uso

1. Descargar los datos abiertos oficiales desde la API del BCRPData:

   ```bash
   python3 loaders.py --desde 2015-01 --hasta 2026-07
   ```

   Esto llena las tablas `precios`, `captura`, `produccion`, `exportaciones` y
   `enso` (índice ONI de la NOAA) con datos reales (reemplaza los datos de
   demostración).

   Para reflejar **captura por zona/departamento** (desembarque de anchoveta CHI por
   departamento: Piura, La Libertad, Ancash, Lima, Ica, Arequipa, Moquegua; fuente
   BCRP/MINPRODUCE) en el mapa/gráfica de zonas:

   ```bash
   python loaders.py --solo-captura-zonas --desde 2015-01 --hasta 2026-08
   # o en la carga completa: python loaders.py --desde 2015-01 --hasta 2026-08 --captura-zonas
   ```

   Para habilitar la gráfica **Top 5 países destino** con la serie referencial incluida
   (totales BCRP distribuidos por participaciones anuales):

   ```bash
   python loaders.py --paises-ref
   ```

   Si se cuenta con consolidado oficial SUNAT por país (desagregado):

   ```bash
   python loaders.py --exportaciones-csv ruta/exportaciones_sunat.csv
   # equivalente: --sunat ruta/exportaciones_sunat.csv
   ```

   > `--solo-captura-zonas`/`--captura-zonas` reemplazan `captura`; `--paises-ref`/`--exportaciones-csv`/`--sunat` reemplazan `exportaciones`.

2. Crear e inicializar la base de datos con datos de demostración (alternativa
   si no hay conexión a internet):

   ```bash
   python3 database.py
   ```

3. Ejecutar el análisis por consola (resumen, correlaciones y modelos):

   ```bash
   python3 analysis.py
   ```

4. Levantar el dashboard:

   ```bash
   python -m streamlit run app.py
   ```

   Se abre en `http://localhost:8501`. En Windows también puedes hacer doble clic
   en `iniciar_dashboard.bat`.

   > Si al escribir `streamlit run app.py` aparece «streamlit no se reconoce como
   > nombre de un cmdlet», usa `python -m streamlit run app.py`: el ejecutable está
   > instalado pero la carpeta `Scripts` de Python no está en el PATH de esa
   > terminal.

5. Recolectar noticias del sector vía web scraping:

   ```bash
   python3 scraper.py
   ```

6. Exportar los datos utilizados a archivos CSV planos en `data/csv/`:

   ```bash
   python3 export_csv.py
   ```

   Genera un CSV por tabla del repositorio (`captura`, `produccion`, `precios`,
   `exportaciones`, `enso`, `temporadas_pesca`, `noticias`) más una copia del
   respaldo `oni_referencia.csv`. `exportaciones.csv` refleja la tabla actual
   (desagregada por país, referencial) y `exportaciones_total_bcrp.csv` conserva el respaldo agregado original.

---

## Modos del dashboard

El dashboard abre en **Historia** y tiene un selector de modo en la parte superior.

### Historia (5 escenas)

| Escena | Mensaje | Interacción |
|---|---|---|
| 1 · El desplome | La captura cayó **73 %** entre enero–julio de 2026 y el mismo periodo de 2025, y arrastró la producción | Selector de variable (captura, producción, exportación, precio) |
| 2 · El océano | El ONI explica **parte** de la caída (R² ≈ 0,22 en 2017–2025), no toda | Selector de indicador (ONI promedio/máximo) y de ventana (2015–2025 / 2017–2025) |
| 3 · La cadena | La captura de hace **2 meses** explica cerca de dos tercios de las exportaciones (r ≈ 0,72) | Deslizador de rezago 0–6 meses |
| 4 · El año 2020 | La pandemia se ve en el **precio** y en la tasa de exportación, no en el desembarque | Selector de indicador (desembarque, precio, tasa) |
| 5 · ¿Y ahora? | Simulador de escenario: ONI, cuotas y precio → captura, producción, exportación e ingreso | Tres deslizadores y banda de incertidumbre ±2σ |

Las escenas usan ventanas fijas y metodológicamente comparables: **2026 se compara
siempre contra enero–julio de 2025**, porque la serie llega hasta julio de 2026.

### Explorar

Conserva el dashboard completo: filtros laterales, KPIs, series, correlaciones,
el bloque de **pregunta central** (análisis económico, climático y comercial 2015–2026:
ingresos no generados, capturas por fase ENSO, precios/exportaciones y dependencia),
análisis ENSO, comparativo 2015–2026 por temporadas, contraste de 2020, modelos y resumen ejecutivo.

### Método

Fuentes, pipeline, tabla de modelos, decisiones metodológicas, glosario y descarga
de cualquier tabla del repositorio en CSV.

### Modo presentación

El interruptor **Modo presentación** (junto al selector de modo) prepara el
dashboard para proyectar:

- Aumenta el tamaño del título, las métricas y el texto.
- Oculta la barra superior de Streamlit (menú, botón *Deploy*, estado).
- Oculta la barra lateral en Historia y Método; en Explorar la mantiene porque
  contiene los filtros.
- Activa **PageDown** / **PageUp** para avanzar y retroceder de escena.

También se puede abrir directamente con la URL:

```
http://localhost:8501/?presentacion=1
```

---

## Fuentes de datos

| Fuente | Tipo | Uso |
|---|---|---|
| PRODUCE / IMARPE | Datos abiertos | Producción pesquera, cuotas, temporadas, suspensiones |
| BCRPData | Datos abiertos / API | Precios, exportaciones y captura de anchoveta |
| NOAA CPC | Datos abiertos | Índice ONI (Oceanic Niño Index) para el análisis ENSO |
| INEI | Datos abiertos | Estadísticas del sector y precios |
| SUNAT (Aduanas) | Datos abiertos | Exportaciones por país destino |
| PRODUCE / IMARPE / portales especializados | Web scraping | Noticias, comunicados y precios de referencia |

Las fuentes se integran mediante **llaves comunes**: `fecha`, `producto` y `pais_destino`.

### Series de BCRPData usadas

| Código | Serie | Tabla destino |
|---|---|---|
| `PN01649XM` | Harina de Pescado - Hamburgo (US$/t) | `precios` |
| `PN38766BM` | Harina de Pescado - Precio de exportación (US$/t) | `precios` |
| `PN38769BM` | Aceite de Pescado - Precio de exportación (US$/t) | `precios` |
| `PN01848AM` | Pesca Marítima - Consumo Industrial - Anchoveta (miles t) | `captura` |
| `PN38765BM` | Harina de Pescado - Volumen de exportación (miles t) | `exportaciones` |
| `PN43461BM` | Pesca y sus manufacturas - Harina de pescado - FOB (millones US$) | `exportaciones` |

> **Nota:** los datos oficiales se cargan con `loaders.py` desde la API del BCRP.
> La producción de harina se **estima** a partir de la anchoveta para consumo
> industrial con un rendimiento de conversión documentado (`RENDIMIENTO_HARINA`),
> porque no existe una serie mensual de producción de harina de acceso directo.
> Si no hay conexión, `database.py` genera datos sintéticos de demostración
> (`seed_demo_data`) para probar el dashboard.

### Archivos CSV utilizados (`data/csv/`)

| Archivo | Contenido | Origen |
|---|---|---|
| `captura.csv` | Captura mensual de anchoveta para consumo industrial (t) | BCRPData `PN01848AM` |
| `produccion.csv` | Producción estimada de harina de pescado (t) | Captura × `RENDIMIENTO_HARINA` |
| `precios.csv` | Precios de harina (Hamburgo y exportación) y aceite (US$/t) | BCRPData `PN01649XM`, `PN38766BM`, `PN38769BM` |
| `exportaciones.csv` | Volumen exportado (t) y valor FOB (US$) de harina | BCRPData `PN38765BM`, `PN43461BM` (o consolidado SUNAT) |
| `enso.csv` | Índice ONI mensual (anomalía Niño 3.4) | NOAA CPC |
| `temporadas_pesca.csv` | Calendario de temporadas, LMTCP, desembarque y avance de cuota | PRODUCE / IMARPE |
| `noticias.csv` | Noticias y comunicados del sector | Web scraping |
| `oni_referencia.csv` | Respaldo local del ONI (1950-01 → 2026-08) | NOAA CPC |

---

## Metodología

1. **Extracción** — descarga de datasets oficiales y web scraping.
2. **Almacenamiento** — consolidación en SQLite con tablas normalizadas.
3. **Integración y limpieza** — unión por llaves comunes, manejo de nulos y unidades.
4. **Análisis exploratorio** — series de tiempo, variaciones y correlaciones.
5. **Modelamiento** — regresión lineal (producción ~ tiempo y exportaciones ~ captura rezagada).
6. **Visualización** — dashboard con filtros y resumen ejecutivo.

---

## Modelos

| Modelo | Variable dependiente | Predictores |
|---|---|---|
| 1 | Producción de harina | Tiempo |
| 2 | Volumen exportado | Captura de anchoveta rezagada (lag 2) |
| 3 | Volumen exportado | Captura de anchoveta (lags 1 y 2) |
| 4 | Captura anual de anchoveta | ONI promedio del año (Fenómeno del Niño) |

Métricas de validación: **R²**, **MAE** y **RMSE** sobre una división entrenamiento/prueba.

**Sobre los rezagos:** la captura se desplaza en el tiempo porque la anchoveta se procesa
y se embarca meses después de ser extraída. Por eso la correlación contemporánea es débil
(r ≈ −0.13), mientras que la captura de hace **2 meses** explica mucho mejor las
exportaciones (r ≈ **0.72**, R² ≈ **0.65**). La función `correlacion_rezagada` permite
explorar la relación para cada rezago y `mejor_rezago` detecta automáticamente el óptimo.

---

## Efecto del Fenómeno del Niño (ENSO)

El índice **ONI** (*Oceanic Niño Index*, NOAA CPC) mide la anomalía mensual de
temperatura del Pacífico ecuatorial. La tabla `enso` guarda la serie 1950–2026
(se descarga del CPC y, si no hay conexión, se usa `data/oni_referencia.csv`).
Se clasifica cada mes con el umbral estándar de ±0,5 °C: **El Niño** (ONI ≥ +0,5),
**La Niña** (ONI ≤ −0,5) y **Neutral**.

La comparación entre fases se hace sobre la serie **desestacionalizada** (cada mes
frente a su promedio histórico del mismo mes calendario) para separar el efecto del
mar del ciclo estacional de pesca. Resultados con los datos 2015–2026:

| Variable | El Niño | La Niña |
|---|---|---|
| Captura de anchoveta | −3 % | +14 % |
| Exportación | −19 % | −5 % |
| Precio de la harina | +8 % | +1 % |

(variación porcentual desestacionalizada respecto de los meses neutrales)

Además, la agregación anual refuerza la relación de fondo: la correlación del ONI
con la captura es **r ≈ −0.47** y con las exportaciones **r ≈ −0.70** (a mayor
calentamiento, menor oferta), mientras que con el precio es **r ≈ +0.43** (la
menor oferta presiona el precio al alza). El modelo 4 cuantifica el efecto: cada
grado de calentamiento del ONI se asocia a una caída de ≈ 0.8 millones de toneladas
en la captura anual.

El dashboard incluye una sección **“Efecto del Fenómeno del Niño (ENSO)”** con la
serie ONI frente a la captura y producción, la variación por fase, el dispersograma
anual y la correlación mensual por rezago. La gráfica de captura vs. ONI tiene un
selector de ventana (**últimos 5 años / 10 años / todo el periodo**) para observar
los eventos recientes.

### Respuesta a la pregunta de investigación (2017–2025)

El dashboard responde de forma explícita: *¿en qué medida las anomalías de
temperatura oceánica asociadas con El Niño se relacionan con la captura de
anchoveta y la producción de harina en el Perú durante 2017–2025?* Con los datos
del periodo (nueve años completos; se excluye 2026 porque la serie de landings
apenas llega hasta julio):

- Correlación anual entre ONI promedio y desembarque: **r ≈ −0.47** (producción:
  idéntica, porque se estima a partir de la captura); con el ONI máximo del año,
  **r ≈ −0.30**.
- Pendiente: **≈ −1.02 millones de t de anchoveta y ≈ −234 mil t de harina por
  cada +1 °C de ONI anual**.
- Varianza explicada: **R² ≈ 0.22** (factor relevante, pero no exclusivo: también
  pesan las cuotas y suspensiones precautorias).
- Efecto en el resto de la cadena: exportaciones **r ≈ −0.70**, precio **r ≈ +0.40**.
- Los años 2023 y 2026 (ONI positivo y capturas excepcionalmente bajas) son los
  casos más claros.

El intervalo de confianza al 95 % de la pendiente anual incluye el cero
(p = 0.203), de modo que a nivel anual la relación es **indicativa pero no
concluyente**: con nueve observaciones anuales el test tiene poca potencia y no
permite descartar que el ONI no tenga efecto propio. El signo negativo, en cambio,
es **consistente** en todos los subconjuntos evaluados (anual, por temporada de
pesca y en base comparable enero–julio). Al restringir el análisis a la **primera
temporada de pesca** (abril–julio, la de mayor volumen) la relación **sí alcanza
significancia** (2017–2025: r = −0.718, p = 0.029, R² = 0.515), lo que refuerza la
existencia de un efecto que se expresa mejor en la ventana de mayor captura.

La estimación se complementa con el ajuste anual (`ajuste_anual_enso`) y los
dispersogramas captura/producción vs. ONI del bloque de respuesta.

---

## Comparativo 2015–2026: El Niño y el desembarque de anchoveta

Sección propia del dashboard que cruza tres dimensiones: el **ONI estacional**
(máximo y promedio anual), el **desembarque de anchoveta** y las **temporadas de
pesca**. Tiene tres pestañas: *Vista anual*, *Temporadas de pesca* y *Relación
estadística*.

### Datos y calendario de temporadas

| Concepto | Definición |
|---|---|
| Desembarque | BCRP `PN01848AM`, consumo industrial de anchoveta (harina y aceite) |
| ONI | NOAA CPC, tres meses móviles centrados; respaldo local en `data/oni_referencia.csv` (1950-01 → 2026-08, coincide con la serie oficial) |
| Temporada 1 | Ventana de primavera-verano (aprox. abril–julio) |
| Temporada 2 | Ventana de desove de verano (aprox. noviembre–enero del año siguiente) |
| LMTCP | Límite Máximo Total de Captura Permisible de la Zona Norte-Centro |

Las ventanas de temporada provienen de las resoluciones de PRODUCE (tabla
`temporadas_pesca`, 21 temporadas documentadas con su resolución, LMTCP y avance
de cuota). Para **2015 T1** y **2018 T1** no se halló resolución publicada, por lo
que se usa la ventana estándar de la norma y se marca como *estimada*.

> **Nota metodológica:** no se detectan temporadas por umbral sobre el desembarque
> (resultó frágil: los picos de landings no coinciden con aperturas reales y
> generan cortes en pleno ciclo). El calendario oficial es la referencia.

### Vista anual

Gráfico de doble eje: barras del desembarque anual (eje izquierdo, en ámbar el
año sin cobertura completa) y líneas del ONI máximo y promedio del año (eje
derecho), con las líneas de umbral de ±0,5 °C. Un selector permite cambiar la
**base de comparación** entre *año calendario completo* y *periodo equivalente
enero–julio*, que deja a 2026 en las mismas condiciones que a los años cerrados.

| Año | Desembarque (Mt) | ONI pico (°C) | Mes del pico |
|---|---|---|---|
| 2015 | 3.616 | 2.59 | dic-2015 |
| 2016 | 2.733 | 2.50 | ene-2016 |
| 2017 | 3.165 | 0.35 | may-2017 |
| 2018 | 6.073 | 1.05 | dic-2018 |
| 2019 | 3.381 | 0.99 | ene-2019 |
| 2020 | 4.321 | 0.71 | ene-2020 |
| 2021 | 5.170 | −0.31 | jun-2021 |
| 2022 | 4.041 | −0.68 | feb-2022 |
| 2023 | 1.981 | 1.99 | dic-2023 |
| 2024 | 4.627 | 1.84 | ene-2024 |
| 2025 | 4.614 | 0.02 | abr-2025 |
| 2026 | 0.842 *(parcial, hasta jul)* | 1.80 | jul-2026 |

> El pico de 2,59 °C (dic-2015) y el de 2,50 °C (ene-2016) son **el mismo evento
> ENSO 2015–16**, no dos eventos distintos. Por eso 2015 y 2016 aparecen como dos
> años cálidos consecutivos y no deben contarse como dos eventos independientes.

### Temporadas de pesca

Gráfico mensual con el desembarque y el ONI, con **cada ventana de pesca
sombreada** (azul la primera temporada, verde la segunda), más la tabla por
temporada con ONI medio y máximo, LMTCP, avance de cuota, resolución y si la
temporada está completa.

Hallazgo estructural: **la primera temporada concentra entre el 26 % y el 78 % del
desembarque anual**. Coincide con el *blooming* costero, cuando la
anchoveta se agrega cerca de la costa y es más capturable; la segunda temporada
aporta el resto. La primera temporada de 2026 (R.M. 085-2026-PRODUCE, del 9 de
abril al 20 de agosto de 2026) sigue en curso, por lo que su desembarque aún no
es comparable con el de las temporadas cerradas.

### Relación estadística

Tests de correlación de Pearson y Spearman para cada subconjunto:

| Ámbito | Indicador ENSO | n | r | p | ρ | R² | Significativo |
|---|---|---|---|---|---|---|---|
| Anual 2017–2025 | ONI promedio | 9 | −0.469 | 0.203 | −0.350 | 0.220 | No |
| Anual 2017–2025 | ONI máximo | 9 | −0.303 | 0.428 | −0.133 | 0.092 | No |
| Anual 2015–2025 | ONI promedio | 11 | −0.465 | 0.150 | −0.518 | 0.216 | No |
| Anual 2015–2025 | ONI máximo | 11 | −0.434 | 0.182 | −0.382 | 0.189 | No |
| Temporada 1 2015–2025 | ONI medio | 11 | −0.346 | 0.297 | −0.100 | 0.120 | No |
| Temporada 1 2015–2025 | ONI máximo | 11 | −0.385 | 0.242 | −0.155 | 0.148 | No |
| Temporada 1 2017–2025 | ONI medio | 9 | −0.718 | 0.029 | −0.433 | 0.515 | **Sí** |
| Temporada 2 2015–2025 | ONI medio | 11 | −0.434 | 0.182 | −0.300 | 0.188 | No |
| Temporada 2 2015–2025 | ONI máximo | 11 | −0.425 | 0.193 | −0.355 | 0.181 | No |
| Temporada 2 2017–2025 | ONI medio | 9 | −0.287 | 0.455 | −0.183 | 0.082 | No |
| Ene–Jul 2017–2025 | ONI máximo | 9 | −0.411 | 0.272 | −0.650 | 0.169 | No |

Además se calcula la **correlación mensual por rezago**: el máximo se alcanza con
un rezago de **+1 mes** (r ≈ −0.15), coherente con el tiempo de maduración del
recurso y con el desfase entre la pesca y el procesamiento.

**Conclusión del bloque:** la relación negativa entre calentamiento del Pacífico y
desembarque de anchoveta es **consistente en signo** en todos los subconjuntos
(anual, por temporada y en base comparable). En el ámbito anual no alcanza
significancia al 5 % con el tamaño muestral disponible (9–11 años), pero la
**primera temporada de 2017 a 2025 sí resulta significativa** (r = −0.718,
p = 0.029, R² = 0.515): en la ventana de pesca principal, un Pacífico más cálido se
asocia con un desembarque menor, y el efecto explica cerca de la mitad de la
variabilidad. La lectura correcta es que el ONI es un factor **relevante y en
ocasiones significativo** dentro de un sistema que también depende de las cuotas,
las suspensiones precautorias y la disponibilidad del recurso.

Además, la sección **“Cadena captura → producción → precio → exportación”** integra
las cuatro series: las indexa a un mismo origen (=100) para compararlas, muestra la
matriz de correlación y la tabla de retrasos que confirma que la captura **antecede**
a la producción y a las exportaciones, mientras el precio se mueve en sentido
inverso por la menor oferta.

---

## El año 2020: cuarentena, temporadas y demanda

Bloque propio del dashboard (ventana fija 2015–2026, independiente de los filtros)
que separa dos canales que se confunden en 2020: el efecto oceanográfico —un ONI
cálido retrasó la apertura de la primera temporada— y el efecto de la pandemia
—caída de la demanda global y de la logística—. La cuarentena nacional se
decretó el 16 de marzo de 2020 y se levantó el 1 de julio de 2020.

### 1. En el desembarque, 2020 no se aparta del patrón pesquero

| Semestre 2020 | Desembarque | vs. base 2015–2019 | vs. base 2021–2024 |
|---|---|---|---|
| Ene–Jun | 1,890 Mt | **−25,2 %** | −10,2 % |
| Jul–Dic | 2,431 Mt | **+91,9 %** | +31,4 % |

El perfil en V es el de un año con la cuota concentrada en el segundo semestre, no
el de una actividad detenida: la pesca no se paralizó, se reprogramó. El
desembarque anual de 2020 (4,32 Mt) está **por encima** de la media 2015–2019
(3,79 Mt). La primera temporada se abrió el 13 de mayo (R.M. 165-2020-PRODUCE),
nueve días después que en 2019 y dentro del rango habitual: 2023 (8 de junio) y
2016 (18 de junio) se abrieron más tarde. El retraso se explica por el ONI cálido
de los primeros meses de 2020 (0,57 °C en marzo) y por la evaluación JJMA de
IMARPE, no por la cuarentena.

### 2. La firma de la pandemia está en el precio y en el canal exportador

| Indicador (Ene–Jun) | Base 2015–2019 | 2020 | Desvío |
|---|---|---|---|
| Precio de la harina (USD/t) | 1 560 | 1 387 | **−11,1 %** |
| Tasa de exportación (% del desembarque) | 23,7 % | 13,9 % | **−41,5 %** |
| Valor exportado (M USD) | 747 | 351 | **−53,0 %** |

El dato decisivo es que **el precio cayó pese a que el desembarque también
cayó**. La relación oferta–precio del sector funciona al revés (2023, con el
menor desembarque de la serie, registró el precio más alto), así que un precio a
la baja con oferta a la baja señala un choque de demanda, no de oferta. El
indicador más limpio es la **tasa de exportación**: la parte del desembarque que
sale al mercado externo pasó de 23,7 % a 13,9 %, es decir, se exportó
proporcionalmente mucho menos.

En el segundo semestre el volumen se recupera (+91,9 % de desembarque, +50,7 %
de exportado) pero el precio sigue por debajo de la base (−6,1 %) y la tasa de
exportación (24,6 %) no recupera el nivel previo (60,9 %): la demanda global, con
China como principal mercado de destino, siguió condicionada por la logística.

### Límites de la lectura

El proyecto no incluye una serie de COVID-19 (casos, aislamientos, movilidad,
PIB), de modo que **no se estima un modelo causal** del efecto pandemia: el
contraste 2020 contra 2015–2019 es descriptivo y mezcla el efecto pandémico con
el ciclo ENSO, el calendario de las temporadas y las cuotas. Además, la serie de
desembarque es mensual agregada y no permite un diseño antes/después con grupo
de control. Lo que sí sostiene la evidencia es la **dirección** de los tres
indicadores (precio, tasa de exportación y valor), no una magnitud causal.

---

## Scraping ético

El módulo `scraper.py` respeta las buenas prácticas:

- Consulta y respeta el archivo `robots.txt` de cada sitio.
- Se identifica con un `User-Agent` propio.
- Limita la frecuencia de peticiones para no afectar los servidores.

---

## Equipo y responsabilidades

| Fase | Responsable principal |
|---|---|
| Web scraping | Integrante 1 |
| Integración y EDA | Integrante 2 |
| Modelamiento | Integrante 3 |
| Dashboard y conclusiones | Todo el grupo |
