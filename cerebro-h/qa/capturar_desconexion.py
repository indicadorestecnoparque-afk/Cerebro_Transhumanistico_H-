"""Captura puntual de #/deteccion durante una desconexion REAL del ESP32
(paso 7 de la validacion: el usuario desconecta/reconecta los 5V a mano)."""
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
CAPTURAS = Path(__file__).resolve().parent / "capturas"

etiqueta = sys.argv[1] if len(sys.argv) > 1 else "desconexion"


def api(ruta):
    with httpx.Client(timeout=5) as c:
        return c.get(BASE + ruta).json()


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    page.goto(BASE + "/#/deteccion")
    time.sleep(1.2)
    page.screenshot(path=str(CAPTURAS / f"g_{etiqueta}.png"))
    browser.close()

print(api("/api/estado"))
