"""Recorrido visual de Cerebro H+ (QA paso 1). Genera capturas en qa/capturas/
y un registro de errores de consola / peticiones fallidas por pantalla.

Uso (desde la raiz del proyecto, con el servidor backend ya corriendo en :8000):
    backend\\.venv\\Scripts\\python qa\\recorrido.py
"""
import json
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
RAIZ = Path(__file__).resolve().parent.parent
CAPTURAS = Path(__file__).resolve().parent / "capturas"
CAPTURAS.mkdir(parents=True, exist_ok=True)

errores_por_pantalla = {}


def api(metodo, ruta, **kw):
    with httpx.Client(timeout=5) as c:
        return c.request(metodo, BASE + ruta, **kw)


def registrar_listeners(page, nombre):
    lista = errores_por_pantalla.setdefault(nombre, [])

    def on_console(msg):
        if msg.type == "error":
            lista.append(f"consola: {msg.text}")

    def on_requestfailed(req):
        lista.append(f"peticion fallida: {req.url} -> {req.failure}")

    def on_response(resp):
        if resp.status >= 400:
            lista.append(f"HTTP {resp.status}: {resp.url}")

    page.on("console", on_console)
    page.on("requestfailed", on_requestfailed)
    page.on("response", on_response)


def shot(page, nombre):
    page.screenshot(path=str(CAPTURAS / f"{nombre}.png"))
    print(f"  captura: {nombre}.png")


def parte_a_presentacion(browser):
    """a) frontend/inicio.html como file://. Confirma que nunca se ve la Bienvenida
    antes de la tarjeta de conexion."""
    print("\n[a] Presentacion (file://inicio.html) + transicion a conexion")
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    registrar_listeners(page, "a_presentacion")
    ruta = (RAIZ / "frontend" / "inicio.html").as_uri()
    page.goto(ruta)

    estados = []
    t0 = time.time()
    i = 0
    while time.time() - t0 < 7:
        ts_ms = int((time.time() - t0) * 1000)
        page.screenshot(path=str(CAPTURAS / f"a_presentacion_{i:02d}_{ts_ms:04d}ms.png"))
        try:
            info = page.evaluate(
                """() => ({
                    href: location.href,
                    hash: location.hash,
                    conConexion: document.documentElement.classList.contains('con-conexion'),
                    appVisibility: document.querySelector('.app') ? getComputedStyle(document.querySelector('.app')).visibility : 'sin-app',
                    bienvenidaVisible: !!document.querySelector('.bienvenida'),
                    conexionVisible: document.getElementById('conexion') ? getComputedStyle(document.getElementById('conexion')).display !== 'none' : false,
                })"""
            )
        except Exception as e:
            info = {"error": str(e)}
        estados.append({"t": round(time.time() - t0, 2), **info})
        time.sleep(0.25)
        i += 1

    (CAPTURAS / "a_presentacion_estados.json").write_text(
        json.dumps(estados, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Analisis automatico: ¿hubo algun instante con bienvenida visible Y la tarjeta
    # de conexion NO visible (o app visible) antes de que termine la conexion?
    problema = None
    for e in estados:
        if e.get("bienvenidaVisible") and e.get("appVisibility") == "visible" and not e.get("conConexion"):
            # bienvenida visible sin estar la conexion activa: normal solo si ya pasamos de largo la conexion
            pass
        if e.get("bienvenidaVisible") and e.get("conConexion"):
            problema = e
            break
    if problema:
        print(f"  !! POSIBLE FALLA: bienvenida visible mientras con-conexion activo: {problema}")
    else:
        print("  OK: no se detecto bienvenida visible mientras la tarjeta de conexion estaba activa.")

    page.close()
    return estados, problema


def parte_b_conexion_automatica(browser):
    """b) #/conexion con el ESP32 conectado: los pasos se completan y pasa sola a #/bienvenida."""
    print("\n[b] #/conexion con ESP32 conectado -> autotransicion a #/bienvenida")
    api("POST", "/api/camara/modo", json={"modo": "esp32"})
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    registrar_listeners(page, "b_conexion")
    page.goto(BASE + "/#/conexion")
    shot(page, "b_conexion_01_inicio")
    time.sleep(1.5)
    shot(page, "b_conexion_02_pasos")
    time.sleep(3.5)
    shot(page, "b_conexion_03_final")
    hash_final = page.evaluate("location.hash")
    print(f"  hash final: {hash_final}")
    page.close()
    return hash_final


def parte_c_pantallas(browser):
    """c) Capturas de cada seccion principal."""
    print("\n[c] Pantallas principales")
    secciones = ["bienvenida", "deteccion", "ensenanza", "memoria", "historial", "operador"]
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    registrar_listeners(page, "c_pantallas")
    page.goto(BASE + "/#/bienvenida")
    time.sleep(1)
    for s in secciones:
        page.evaluate(f"location.hash = '#/{s}'")
        time.sleep(0.8)
        shot(page, f"c_{s}")
    page.close()


def espera_estado(objetivo, intentos=20, pausa=0.5):
    for _ in range(intentos):
        r = api("GET", "/api/estado")
        if r.json().get("estado") == objetivo:
            return True
        time.sleep(pausa)
    return False


def parte_d_escenarios(browser):
    """d) Escenarios del simulador en #/deteccion: sin_conexion, modo_ap, imagen_danada."""
    print("\n[d] Escenarios del simulador en #/deteccion")
    api("POST", "/api/camara/modo", json={"modo": "simulador"})
    api("POST", "/api/simulador/escenario", json={"escenario": "normal"})
    espera_estado("conectado")

    page = browser.new_page(viewport={"width": 1366, "height": 768})
    registrar_listeners(page, "d_escenarios")
    page.goto(BASE + "/#/deteccion")
    time.sleep(1)
    shot(page, "d_deteccion_00_normal")

    for escenario, duracion, espera_seg, etiqueta in [
        ("sin_conexion", 25, 6, "d_deteccion_01_sin_conexion"),
        ("modo_ap", 25, 6, "d_deteccion_02_modo_ap"),
    ]:
        api("POST", "/api/simulador/escenario", json={"escenario": escenario, "duracion": duracion})
        time.sleep(espera_seg)
        page.reload()
        time.sleep(0.8)
        shot(page, etiqueta)
        api("POST", "/api/simulador/escenario", json={"escenario": "normal"})
        espera_estado("conectado")
        time.sleep(0.5)

    # imagen_danada: efecto inmediato (una imagen truncada) + aviso visible unos segundos
    api("POST", "/api/simulador/escenario", json={"escenario": "imagen_danada"})
    time.sleep(1.5)
    page.reload()
    time.sleep(0.8)
    shot(page, "d_deteccion_03_imagen_danada")

    page.close()
    # Dejar el sistema como estaba (modo configurado = esp32, segun backend/.env)
    api("POST", "/api/camara/modo", json={"modo": "esp32"})


def parte_e_ventana_pequena(browser):
    """e) Ventana pequena (683x650) en #/conexion con la guia AP abierta."""
    print("\n[e] Ventana pequena 683x650 en #/conexion con guia AP")
    api("POST", "/api/camara/modo", json={"modo": "simulador"})
    api("POST", "/api/simulador/escenario", json={"escenario": "modo_ap"})
    espera_estado("modo_ap", intentos=20, pausa=0.5)

    page = browser.new_page(viewport={"width": 683, "height": 650})
    registrar_listeners(page, "e_ventana_pequena")
    page.goto(BASE + "/#/conexion")
    time.sleep(1.5)
    shot(page, "e_conexion_pequena_01_opciones")
    try:
        page.click("[data-op='ap']", timeout=3000)
        time.sleep(0.5)
        shot(page, "e_conexion_pequena_02_guia_ap")
    except Exception as ex:
        errores_por_pantalla.setdefault("e_ventana_pequena", []).append(f"no se pudo abrir la guia AP: {ex}")

    page.close()
    api("POST", "/api/simulador/escenario", json={"escenario": "normal"})
    api("POST", "/api/camara/modo", json={"modo": "esp32"})


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            estados_a, problema_a = parte_a_presentacion(browser)
            hash_final_b = parte_b_conexion_automatica(browser)
            parte_c_pantallas(browser)
            parte_d_escenarios(browser)
            parte_e_ventana_pequena(browser)
        finally:
            browser.close()

    resumen = {
        "a_problema_bienvenida_prematura": problema_a,
        "b_hash_final_tras_autotransicion": hash_final_b,
        "errores_por_pantalla": errores_por_pantalla,
    }
    (CAPTURAS.parent / "resumen_recorrido.json").write_text(
        json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("\nResumen guardado en qa/resumen_recorrido.json")
    print(json.dumps(resumen, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
