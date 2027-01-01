"""Diagnóstico de la cámara ESP32 antes de conectarla al aplicativo.

Uso (desde la carpeta backend/, con el entorno virtual):
    .venv\\Scripts\\python herramientas\\probar_esp32.py http://192.168.1.50
    .venv\\Scripts\\python herramientas\\probar_esp32.py http://192.168.1.50 --capturas 20

Comprueba que:
  1. El dispositivo responde en la red.
  2. GET /capture entrega fotos JPEG completas (las mismas que pedirá el backend).
  3. El tiempo de respuesta permite pedir una imagen por segundo (RNF-01).
Guarda la última foto como prueba_esp32.jpg para revisarla.
"""
import argparse
import io
import statistics
import sys
import time
from pathlib import Path

import httpx
from PIL import Image

OK, FALLA, AVISO = "[ OK ]", "[FALLA]", "[AVISO]"


def main() -> int:
    ap = argparse.ArgumentParser(description="Diagnóstico del ESP32-CAM para Cerebro H+")
    ap.add_argument("url", help="Dirección del ESP32, por ejemplo http://192.168.1.50")
    ap.add_argument("--capturas", type=int, default=10, help="Cuántas fotos pedir (por defecto 10)")
    ap.add_argument("--ruta", default="/capture", help="Ruta de captura (por defecto /capture)")
    args = ap.parse_args()
    base = args.url.rstrip("/")
    if not base.startswith("http"):
        base = "http://" + base

    print(f"\nDiagnóstico de la cámara en {base}\n" + "-" * 60)
    errores = 0
    with httpx.Client(timeout=5.0) as cliente:
        # 1. ¿Responde?
        try:
            r = cliente.get(base + "/estado")
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json"):
                e = r.json()
                print(f"{OK} Dispositivo: {e.get('dispositivo')} · modo {e.get('modo')} · red {e.get('red')}")
                print(f"       Señal: {e.get('senal_dbm')} dBm · cámara: {'lista' if e.get('camara') else 'NO'} · "
                      f"PSRAM: {'sí' if e.get('psram') else 'no'}")
                if e.get("senal_dbm") and e["senal_dbm"] < -75:
                    print(f"{AVISO} Señal Wi-Fi débil: acerque el ESP32 al router.")
                if not e.get("camara"):
                    print(f"{FALLA} El firmware no pudo iniciar la cámara (revise el cable plano y el modelo de placa).")
                    errores += 1
            else:
                print(f"{OK} El dispositivo responde (firmware sin /estado, p. ej. CameraWebServer).")
        except httpx.HTTPError as ex:
            print(f"{FALLA} No hay respuesta en {base}: {ex.__class__.__name__}")
            print("       Revise: misma red Wi-Fi (2,4 GHz) que el PC, IP correcta (monitor serie) y que el ESP32 esté encendido.")
            return 1

        # 2 y 3. Capturas
        tiempos, tamanos, ultima = [], [], None
        for i in range(1, args.capturas + 1):
            t0 = time.perf_counter()
            try:
                r = cliente.get(base + args.ruta)
                dt = time.perf_counter() - t0
                r.raise_for_status()
                img = Image.open(io.BytesIO(r.content))
                img.load()  # falla si la imagen llegó incompleta
                tiempos.append(dt)
                tamanos.append(len(r.content))
                ultima = (r.content, img.size)
                print(f"{OK} Foto {i:>2}: {img.size[0]}x{img.size[1]} · {len(r.content) / 1024:.0f} KB · {dt * 1000:.0f} ms")
            except Exception as ex:  # noqa: BLE001
                errores += 1
                print(f"{FALLA} Foto {i:>2}: {ex.__class__.__name__}: {str(ex)[:80]}")
            time.sleep(0.2)

    print("-" * 60)
    if tiempos:
        prom = statistics.mean(tiempos)
        print(f"Fotos correctas: {len(tiempos)}/{args.capturas} · tiempo promedio {prom * 1000:.0f} ms · "
              f"máximo {max(tiempos) * 1000:.0f} ms · tamaño promedio {statistics.mean(tamanos) / 1024:.0f} KB")
        if prom > 1.0:
            print(f"{AVISO} Más de 1 s por foto: suba INTERVALO_CAPTURA en el .env (p. ej. 2.0) o baje la resolución.")
        Path("prueba_esp32.jpg").write_bytes(ultima[0])
        print("Última foto guardada en: prueba_esp32.jpg (ábrala para revisar enfoque y luz).")
    if errores == 0:
        print(f"\n{OK} Todo bien. Configure en backend/.env:\n       MODO_CAMARA=esp32\n       ESP32_URL={base}\n")
        return 0
    print(f"\n{FALLA} Hubo {errores} error(es). Revise la guía de pruebas antes de conectar el aplicativo.\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
