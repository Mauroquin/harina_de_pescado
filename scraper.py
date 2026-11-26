"""Extraccion de datos no estructurados del sector pesquero via web scraping.

Obtiene noticias, comunicados y precios publicados en portales del sector
(PRODUCE, IMARPE y sitios especializados). Respeta el archivo robots.txt,
se identifica con un User-Agent propio y limita la frecuencia de peticiones.
"""

from __future__ import annotations

import re
import time
import urllib.robotparser as robotparser
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

from database import DB_PATH, upsert_dataframe

USER_AGENT = "ProyectoHarinaPescadoBot/1.0 (uso academico; +https://www.gob.pe)"
REQUEST_DELAY = 2.0
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "es-PE,es;q=0.9"}
PATRON_NOTICIA = r"/noticias/\d+"

FUENTES_NOTICIAS = {
    "PRODUCE": "https://www.gob.pe/institucion/produce/noticias",
    "IMARPE": "https://www.gob.pe/institucion/imarpe/noticias",
}


def can_fetch(url: str, user_agent: str = USER_AGENT) -> bool:
    """Consulta el robots.txt del sitio y decide si se puede acceder a la URL."""
    partes = urlparse(url)
    robots_url = f"{partes.scheme}://{partes.netloc}/robots.txt"
    rp = robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        rp.read()
    except Exception:
        return True
    return rp.can_fetch(user_agent, url)


def fetch_html(url: str, timeout: int = 20) -> str:
    """Descarga el HTML de una URL estatica respetando robots.txt."""
    if not can_fetch(url):
        raise PermissionError(f"robots.txt no permite acceder a {url}")
    time.sleep(REQUEST_DELAY)
    respuesta = requests.get(url, headers=HEADERS, timeout=timeout)
    respuesta.raise_for_status()
    return respuesta.text


def fetch_html_selenium(url: str, wait_selector: str | None = None, timeout: int = 20) -> str:
    """Descarga el HTML de una pagina con contenido dinamico usando Selenium."""
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait

    if not can_fetch(url):
        raise PermissionError(f"robots.txt no permite acceder a {url}")
    opciones = webdriver.ChromeOptions()
    opciones.add_argument("--headless=new")
    opciones.add_argument("--no-sandbox")
    opciones.add_argument(f"--user-agent={USER_AGENT}")
    driver = webdriver.Chrome(options=opciones)
    try:
        driver.get(url)
        if wait_selector:
            WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, wait_selector))
            )
        return driver.page_source
    finally:
        driver.quit()


def parse_noticias(html: str, fuente: str, base_url: str = "",
                   patron: str = PATRON_NOTICIA) -> pd.DataFrame:
    """Extrae titulares y enlaces de una pagina de noticias.

    El parametro ``patron`` filtra los enlaces que corresponden a notas
    periodisticas y descarta los enlaces de navegacion del portal.
    """
    soup = BeautifulSoup(html, "lxml")
    expresion = re.compile(patron)
    hoy = date.today().isoformat()
    vistos = set()
    registros = []
    for ancla in soup.select("a[href]"):
        href = ancla.get("href")
        if not href or not expresion.search(href):
            continue
        url = urljoin(base_url, href)
        if url in vistos or not url.startswith("http"):
            continue
        titulo = ancla.get_text(strip=True)
        if len(titulo) < 20:
            continue
        vistos.add(url)
        registros.append({
            "fecha": hoy,
            "fuente": fuente,
            "titulo": titulo,
            "url": url,
            "resumen": "",
        })
    if not registros:
        return pd.DataFrame(columns=["fecha", "fuente", "titulo", "url", "resumen"])
    return pd.DataFrame(registros).drop_duplicates(subset=["titulo"]).reset_index(drop=True)


def parse_precios(html: str, fuente: str, selector_tabla: str) -> pd.DataFrame:
    """Convierte la primera tabla HTML que coincide con el selector en un DataFrame."""
    soup = BeautifulSoup(html, "lxml")
    tabla = soup.select_one(selector_tabla)
    if tabla is None:
        return pd.DataFrame()
    df = pd.read_html(str(tabla))[0]
    df["fuente"] = fuente
    df["fecha"] = date.today().isoformat()
    return df


def scrape_noticias(fuentes: dict[str, str] | None = None, guardar: bool = True,
                    db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """Recorre las fuentes configuradas y consolida los titulares encontrados."""
    fuentes = fuentes or FUENTES_NOTICIAS
    partes = []
    for fuente, url in fuentes.items():
        try:
            html = fetch_html(url)
            partes.append(parse_noticias(html, fuente, base_url=url))
            print(f"[ok] {fuente}: {len(partes[-1])} titulares")
        except Exception as error:
            print(f"[aviso] {fuente}: {error}")
    if not partes:
        return pd.DataFrame(columns=["fecha", "fuente", "titulo", "url", "resumen"])
    noticias = pd.concat(partes, ignore_index=True)
    if guardar and not noticias.empty:
        upsert_dataframe(noticias, "noticias", db_path)
    return noticias


def scrape_precios(fuentes: dict[str, str] | None = None, selector_tabla: str = "table",
                   guardar: bool = True, db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """Extrae tablas de precios de referencia de portales especializados."""
    fuentes = fuentes or {}
    partes = []
    for fuente, url in fuentes.items():
        try:
            html = fetch_html(url)
            tabla = parse_precios(html, fuente, selector_tabla)
            if not tabla.empty:
                partes.append(tabla)
                print(f"[ok] {fuente}: {len(tabla)} filas de precios")
        except Exception as error:
            print(f"[aviso] {fuente}: {error}")
    if not partes:
        return pd.DataFrame()
    precios = pd.concat(partes, ignore_index=True)
    return precios


if __name__ == "__main__":
    print("Iniciando scraping de noticias del sector pesquero...")
    resultado = scrape_noticias()
    print(f"Total de noticias recolectadas: {len(resultado)}")
