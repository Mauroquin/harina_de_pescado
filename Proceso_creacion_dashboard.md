# Proceso de creación del dashboard — Harina de pescado en el Perú

Este documento describe **qué archivos intervienen, cómo se importan los datos, dónde se guardan y cómo se interpretan** para construir el dashboard (Streamlit + Plotly) del mercado peruano de harina de pescado (2015–2026).

---

## 1. Archivos del proyecto y qué hace cada uno

| Archivo | Qué hace |
|---|---|
| `loaders.py` | **Importa** datos abiertos: API de BCRPData (JSON), ONI de NOAA CPC (texto/CSV), calendario de temporadas de pesca (constantes embebidas) y CSV de SUNAT. Convierte unidades y fechas y escribe en SQLite. |
| `scraper.py` | **Importa** noticias de PRODUCE e IMARPE mediante web scraping ético (respeta `robots.txt`, User-Agent propio y retardo de 2 s). Guarda los titulares en la tabla `noticias`. |
| `database.py` | **Guarda** los datos. Crea el esquema SQLite (7 tablas), normaliza fechas a `YYYY-MM-DD`, hace `INSERT OR REPLACE` (upsert), lee tablas como DataFrame y contiene `seed_demo_data()` (datos sintéticos de respaldo 2015–2026 con semilla 42). |
| `analysis.py` | **Interpreta** los datos: KPIs, series, correlaciones con rezagos, ENSO, temporadas de pesca, análisis 2020, pruebas estadísticas y modelos de regresión. No escribe en disco. |
| `app.py` | **Presenta** el dashboard en Streamlit: modo Historia (5 escenas), Explorar y Método, con filtros, gráficos Plotly, mapa, simulador, tablas y descarga CSV en memoria. Es el archivo que se ejecuta. |
| `export_csv.py` | Copia las 7 tablas de SQLite a `data/csv/*.csv` (UTF-8) para compartir/versionar los datos en formato plano. |
| `iniciar_dashboard.bat` | Lanza el dashboard desde Windows dentro de WSL Ubuntu con `.venv/bin/python -m streamlit run app.py`. |
| `requirements.txt` | Dependencias: pandas, numpy, requests, beautifulsoup4, lxml, selenium, scikit-learn, scipy, statsmodels, plotly, streamlit. |

---

## 2. Cómo se importan los datos (fuentes → ingestas)

### Fuentes externas
| Fuente | Formato | Función de carga | Tabla destino |
|---|---|---|---|
| BCRPData API | JSON | `loaders.descargar_bcrp()` (`loaders.py:150-170`) → `cargar_precios`, `cargar_captura`, `cargar_produccion`, `cargar_exportaciones` (`loaders.py:173-271`) | `precios`, `captura`, `produccion`, `exportaciones` |
| NOAA CPC (Índice Oceánico Niño) | Texto por estaciones de 3 meses | `loaders.descargar_oni()` → `parsear_oni()` (`loaders.py:274-295`) | `enso` |
| `data/oni_referencia.csv` (respaldo local ONI) | CSV | `loaders.cargar_enso()` (`loaders.py:298-314`) | `enso` |
| SUNAT / CSV propio | CSV de 5 columnas | `loaders.cargar_sunat_exportaciones()` (`loaders.py:330-343`) | `exportaciones` |
| Resoluciones PRODUCE (R.M., LMTCP, desembarque) | Lista embebida en código | `TEMPORADAS_PESCA` (`loaders.py:34-98`) → `cargar_temporadas_pesca()` (`loaders.py:317-327`) | `temporadas_pesca` |
| PRODUCE / IMARPE | HTML | `scraper.scrape_noticias()` (`scraper.py:129-146`) | `noticias` |
| Sin internet | Sintético con numpy (semilla 42) | `database.seed_demo_data()` (`database.py:168-251`) | 5 tablas de ejemplo |

### Transformación durante la importación (limpieza y unidades)
- Periodos tipo `Ene.2026` → fecha `Timestamp`; valores no numéricos → `NaN` → se descartan (`loaders.py:133-147, 207, 229, 250`).
- Escalas BCRP: captura `×1000` t; volumen exportado `×1000` t; valor FOB `×1 000 000` USD (`loaders.py:212, 268-269`).
- Producción estimada = captura `×1000` × rendimiento `0.23` (`loaders.py:20-26, 254`).
- ONI: cada estación de 3 meses se asigna al **mes central** (`loaders.py:127-130, 274-288`).
- Claves de integración comunes: `fecha`, `producto`, `pais_destino`.

### Flujo en tiempo de ejecución del dashboard
```
app.main()  (app.py:864)
  └─ app.cargar(str(DB_PATH))  (app.py:89-93, con @st.cache_data)
       ├─ si la tabla produccion está vacía → database.seed_demo_data()  (app.py:91-92)
       └─ analysis.cargar_datos()  (analysis.py:33-51)
            └─ database.read_table() × 7  (database.py:135-144)
       → diccionario de DataFrames en memoria → análisis → gráficos Plotly/Streamlit
```
El dashboard **no lee los CSV como fuente**: solo verifica que existan dos de ellos para una nota metodológica (`app.py:1306-1310`) y ofrece una descarga CSV generada en memoria (`app.py:844`).

---

## 3. Cómo se guardan los datos

### Base de datos SQLite (fuente única en ejecución)
Ruta: `data/harina_pescado.db` (`database.py:15-17`). Esquema definido en `database.py:29-97`:

| Tabla | Columnas (clave primaria) |
|---|---|
| `captura` | `fecha`, `recurso`, `zona`, `toneladas` — PK `(fecha, recurso, zona)` |
| `produccion` | `fecha`, `producto`, `toneladas` — PK `(fecha, producto)` |
| `precios` | `fecha`, `producto`, `precio_usd_t`, `fuente` (default `'BCRP'`) — PK `(fecha, producto, fuente)` |
| `exportaciones` | `fecha`, `producto`, `pais_destino`, `volumen_t`, `valor_usd` — PK `(fecha, producto, pais_destino)` |
| `enso` | `fecha`, `oni` — PK `(fecha)` |
| `temporadas_pesca` | `anio`, `temporada`, `inicio`, `fin`, `lmtcp_t`, `desembarque_oficial_t`, `avance_cuota`, `resolucion`, `fuente` — PK `(anio, temporada)` |
| `noticias` | `fecha`, `fuente`, `titulo`, `url`, `resumen` — PK `(fecha, fuente, titulo)` |

- Escritura: `upsert_dataframe()` con `INSERT OR REPLACE` (`database.py:116-132`); borrado controlado con `vaciar_tablas()` (`database.py:152-165`).
- Lectura: `read_table()` → `SELECT *` y convierte `fecha` a `datetime` (`database.py:135-144`).
- Las claves primarias compuestas evitan duplicados y permiten reemplazar registros al recargar.

### Copia plana en CSV (`data/csv/`)
Generada por `export_csv.py:42-49`: `captura.csv`, `produccion.csv`, `precios.csv`, `exportaciones.csv`, `enso.csv`, `temporadas_pesca.csv`, `noticias.csv` y `oni_referencia.csv`. Además hay referencias `exportaciones_paises_top5_ref.csv` y `exportaciones_total_bcrp.csv`.

### Cachés
- `app.cargar` usa `@st.cache_data` (`app.py:89`): caché **en memoria** de los DataFrames durante la sesión de Streamlit.
- No se usan Parquet/Pickle/Feather; los `.pyc` de `__pycache__` son solo bytecode.

---

## 4. Cómo se interpretan los datos (análisis → visualización)

| Interpretación | Dónde | Qué calcula |
|---|---|---|
| KPIs | `analysis.py:54-94` | Último valor de producción, precio y valor exportado; variación interanual frente a 12 meses atrás (`iloc[-1]` vs `iloc[-13]`). |
| Serie consolidada | `analysis.py:97-117` | Captura, producción, exportado, valor FOB y precio por fecha + matriz de correlación. |
| Rezagos | `analysis.py:120-193` | Correlación de −12 a +12 meses (`correlacion_rezagada`), mejor rezago por |r| máximo y relación captura↔exportación. En la app: slider 0–6 (`app.py:341-345`). |
| ENSO | `analysis.py:196-294, 643-785` | ONI con umbral ±0,5 °C → El Niño / La Niña / Neutral; desestacionalización por mes; test de Pearson/Spearman, `linregress`, IC 95 % y p-valor. |
| Temporadas de pesca | `analysis.py:297-484` | Ventanas oficiales + ventana estándar (T1 abril–julio, T2 noviembre–enero), cruce con ONI, cuota (LMTCP) y `% del año`; comparación ene–jul equivalente. |
| Año 2020 (pandemia) | `analysis.py:487-640` | Semestres vs bases 2015–2019 y 2021–2024; tasa de exportación `exportado/captura×100`; desvíos de precio y valor. Se declara descriptivo, no causal. |
| Modelos | `analysis.py:806-875` | `LinearRegression` con split 80/20 sin barajar (semilla 42): (1) producción ~ tiempo, (2) exportaciones ~ captura rezagada, (3) exportaciones ~ lag1+lag2; métricas R², MAE, RMSE. |
| Bloques de la pregunta central | `analysis.py:878-1129` | Económico (brecha FOB vs promedio 2017–2025 como *proxy*), climático (estadísticas por fase) y comercial (precio FOB implícito, participación por destino, HHI). |
| Resumen ejecutivo | `analysis.py:1132-1199` | Frases automáticas con KPIs, mejor rezago, fase ENSO, brecha FOB y concentración. |
| Visualización | `app.py:143-2511` | Líneas, barras, dispersión con `trendline="ols"`, mapa animado `scatter_geo`, mapa de calor de correlaciones, banda ±2σ del simulador, `st.metric`, tablas y pestañas. |

### Cadena completa resumida
```
Fuentes (BCRP · NOAA · SUNAT · PRODUCE/IMARPE · sintético)
   → loaders.py / scraper.py / database.seed_demo_data()
   → data/harina_pescado.db  (SQLite, 7 tablas)
   → app.cargar() [caché] → analysis.cargar_datos()
   → analysis.py (KPIs, rezagos, ENSO, temporadas, 2020, regresiones)
   → app.py (Historia / Explorar / Método, Plotly + Streamlit)
   → export_csv.py (copia en data/csv/ para documentación)
```

---

## 5. Cómo ejecutar el proceso

1. Instalar dependencias: `.venv/bin/python -m pip install -r requirements.txt`
2. (Opcional) Recargar datos reales: `.venv/bin/python loaders.py` (admite `--desde`, `--hasta`, `--sunat`, `--paises-ref`, `--captura-zonas`).
3. (Opcional) Actualizar noticias: `.venv/bin/python scraper.py`.
4. (Opcional) Exportar CSV: `.venv/bin/python export_csv.py`.
5. Iniciar dashboard: doble clic en `iniciar_dashboard.bat` o `.venv/bin/python -m streamlit run app.py` → `http://localhost:8501`.
6. Verificación analítica por consola: `.venv/bin/python analysis.py`.

> Si `produccion` está vacía, el propio dashboard siembra datos de demostración (`app.py:91-92`), por lo que siempre puede arrancar sin conexión.

*Referencias: `database.py:15-97`, `loaders.py:150-400`, `analysis.py:33-51`, `app.py:89-93`, `export_csv.py:42-49`, `README.md:217-289`, `Guia_Exposicion_Dashboard.md:31-71`.*
