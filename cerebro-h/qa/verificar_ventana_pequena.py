"""Verificacion puntual: en ventana 683x650, #/conexion con guia AP abierta,
confirma si el contenido se corta de forma irrecuperable o si basta con
hacer scroll dentro de la tarjeta."""
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
CAPTURAS = Path(__file__).resolve().parent / "capturas"


def api(metodo, ruta, **kw):
    with httpx.Client(timeout=5) as c:
        return c.request(metodo, BASE + ruta, **kw)


def espera_estado(objetivo, intentos=20, pausa=0.5):
    for _ in range(intentos):
        r = api("GET", "/api/estado")
        if r.json().get("estado") == objetivo:
            return True
        time.sleep(pausa)
    return False


with sync_playwright() as p:
    api("POST", "/api/camara/modo", json={"modo": "simulador"})
    api("POST", "/api/simulador/escenario", json={"escenario": "modo_ap"})
    espera_estado("modo_ap")

    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 683, "height": 650})
    page.goto(BASE + "/#/conexion")
    time.sleep(1.5)
    page.click("[data-op='ap']")
    time.sleep(0.5)

    # 1) viewport tal cual (lo que ve el usuario sin tocar nada)
    page.screenshot(path=str(CAPTURAS / "e_verif_01_viewport.png"))

    # 2) info de scroll: hace falta scroll para ver la guia?
    info = page.evaluate(
        """() => {
            const cont = document.getElementById('conexion');
            const guia = document.getElementById('cx-guia');
            const r = guia ? guia.getBoundingClientRect() : null;
            return {
                contScrollHeight: cont.scrollHeight,
                contClientHeight: cont.clientHeight,
                necesitaScroll: cont.scrollHeight > cont.clientHeight,
                guiaTop: r ? r.top : null,
                guiaBottom: r ? r.bottom : null,
                guiaOculta: guia ? guia.classList.contains('oculto') : null,
            };
        }"""
    )
    print("info scroll:", info)

    # 3) pagina completa (full_page) para ver todo el contenido real
    page.screenshot(path=str(CAPTURAS / "e_verif_02_full_page.png"), full_page=True)

    # 4) si hace falta scroll, hacerlo dentro del contenedor y volver a capturar
    if info["necesitaScroll"]:
        page.evaluate("document.getElementById('conexion').scrollTop = document.getElementById('conexion').scrollHeight")
        time.sleep(0.3)
        page.screenshot(path=str(CAPTURAS / "e_verif_03_scrolleado.png"))

    browser.close()
    api("POST", "/api/simulador/escenario", json={"escenario": "normal"})
    api("POST", "/api/camara/modo", json={"modo": "esp32"})

print("listo")
