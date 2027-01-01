"""Pruebas del paso 2: detección de personas y objetos (RF-04, RF-05, RF-06, RF-11, RNF-05).

Ejecutar desde backend/:  python -m pytest -q
"""
import io
import os
import tempfile
import time
from datetime import datetime

os.environ.setdefault("CEREBRO_DATA_DIR", tempfile.mkdtemp(prefix="cerebro_test_"))
os.environ.setdefault("MODO_CAMARA", "simulador")
os.environ.setdefault("SIM_DEMORA_INICIO", "0")

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app import config, database  # noqa: E402
from app.detector import (Objeto, interpretar_salida, nivel_confianza, preparar,  # noqa: E402
                          suprimir_duplicados)
from app.main import app  # noqa: E402
from app.procesador import Procesador, guardar_recorte, ruta_recorte_segura  # noqa: E402


def objeto(clase=39, etiqueta="botella", confianza=0.9, caja=(0.25, 0.25, 0.75, 0.75)):
    return Objeto(clase=clase, etiqueta=etiqueta, categoria="persona" if clase == 0 else "objeto",
                  confianza=confianza, nivel=nivel_confianza(confianza), caja=caja)


def jpeg(ancho=320, alto=240) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (ancho, alto), (40, 120, 200)).save(buf, "JPEG")
    return buf.getvalue()


def test_niveles_de_confianza():
    """RF-05: alta ≥ 0,70 · media ≥ 0,50 · baja (incierto) por debajo."""
    assert nivel_confianza(0.88) == "alta"
    assert nivel_confianza(0.70) == "alta"
    assert nivel_confianza(0.55) == "media"
    assert nivel_confianza(0.38) == "baja"
    assert objeto(confianza=0.38).incierto and not objeto(confianza=0.6).incierto


def test_preparar_conserva_proporcion():
    tensor, escala, rx, ry = preparar(Image.new("RGB", (640, 480)), 480)
    assert tensor.shape == (1, 3, 480, 480) and tensor.dtype == np.float32
    assert escala == pytest.approx(0.75) and rx == 0 and ry == 60   # relleno arriba y abajo


def test_suprimir_duplicados():
    cajas = np.array([[0, 0, 10, 10], [1, 1, 10, 10], [50, 50, 60, 60], [0, 0, 10, 10]], dtype=float)
    puntajes = np.array([0.9, 0.8, 0.7, 0.6])
    clases = np.array([0, 0, 0, 5])          # la última es de otra clase: no se suprime
    assert suprimir_duplicados(cajas, puntajes, clases, 0.45) == [0, 2, 3]


def test_interpretar_salida_devuelve_cajas_en_la_imagen_original():
    """Una caja en el espacio del modelo (con relleno) vuelve a coordenadas de la imagen."""
    salida = np.zeros((1, 84, 3), dtype=np.float32)
    # imagen 640x480 -> modelo 480 (escala 0,75, relleno vertical 60)
    salida[0, :4, 0] = [240, 240, 120, 90]     # cx, cy, w, h de una persona en el centro
    salida[0, 4 + 0, 0] = 0.91
    salida[0, :4, 1] = [100, 100, 20, 20]
    salida[0, 4 + 39, 1] = 0.40                # botella con confianza baja -> incierta
    salida[0, :4, 2] = [300, 300, 20, 20]
    salida[0, 4 + 39, 2] = 0.10                # por debajo de la mínima -> se descarta
    objetos = interpretar_salida(salida, 0.75, 0, 60, 640, 480, 0.30, 0.45, 20)
    assert [o.etiqueta for o in objetos] == ["persona", "botella"]
    persona, botella = objetos
    assert persona.categoria == "persona" and persona.nivel == "alta"
    assert botella.categoria == "objeto" and botella.incierto
    x1, y1, x2, y2 = persona.caja
    assert (x1 * 640, y1 * 480, x2 * 640, y2 * 480) == pytest.approx((240, 180, 400, 300), abs=0.5)


def test_registro_una_vez_por_aparicion():
    """RF-11: un elemento a la vista se registra una vez; se repite solo si desaparece."""
    p = Procesador()
    t = 1000.0
    assert len(p._por_registrar([objeto(), objeto(confianza=0.7)], t)) == 1   # 1 por tipo
    assert p._por_registrar([objeto()], t + 1) == []                          # sigue a la vista
    assert p._por_registrar([objeto()], t + 2) == []
    assert len(p._por_registrar([objeto()], t + 2 + config.REGISTRO_PAUSA_SEG + 1)) == 1  # volvió
    assert len(p._por_registrar([objeto(clase=0, etiqueta="persona")], t + 3)) == 1       # otro tipo


def test_incierto_se_registra_solo_si_se_confirma():
    """Una lectura incierta de una sola imagen no llena el historial; si se repite, sí queda."""
    p = Procesador()
    dudosa = objeto(clase=59, etiqueta="cama", confianza=0.35)
    assert p._por_registrar([dudosa], 10.0) == []                 # aparece una vez
    assert p._por_registrar([], 10.5) == []                       # desaparece
    assert p._por_registrar([dudosa], 11.0) == []                 # vuelve, pero suelta
    assert len(p._por_registrar([dudosa], 11.5)) == 1             # se repite: se registra
    assert p._por_registrar([dudosa], 12.0) == []                 # sigue a la vista


def test_corte_de_conexion_no_cuenta_como_ausencia():
    """Durante un corte no hay análisis: el reloj casi no avanza y no se duplican registros."""
    p = Procesador()
    assert p._avanzar_reloj(1000.0) == 0.0
    assert p._avanzar_reloj(1000.4) == pytest.approx(0.4)
    assert len(p._por_registrar([objeto()], p._reloj)) == 1
    p._avanzar_reloj(1060.0)                                      # 1 minuto sin imágenes
    assert p._reloj < config.REGISTRO_PAUSA_SEG
    assert p._por_registrar([objeto()], p._reloj) == []           # al volver no se repite


def test_recorte_en_carpeta_privada():
    """RNF-05: el recorte queda dentro de data/imagenes y no se puede salir de esa carpeta."""
    imagen = Image.new("RGB", (320, 240), (10, 200, 10))
    ruta = guardar_recorte(imagen, objeto(), datetime.now())
    completa = ruta_recorte_segura(ruta)
    assert completa and completa.is_file() and config.IMAGENES_DIR.resolve() in completa.parents
    assert ruta_recorte_segura("../cerebro.db") is None
    assert ruta_recorte_segura("") is None


class DetectorFalso:
    nombre = "falso"

    def __init__(self, objetos):
        self.objetos = objetos

    def detectar(self, imagen):
        return self.objetos


def test_analizar_registra_y_expone_por_api():
    """Recorrido completo con un detector de prueba: análisis, registro, historial y recorte."""
    with TestClient(app) as cliente:
        p = Procesador(estado_modelo="listo",
                       detector=DetectorFalso([objeto(), objeto(clase=0, etiqueta="persona", confianza=0.35)]))
        inicio = time.monotonic()
        p.analizar(jpeg(), seq=7, recibida_ts=inicio, recibida_hora=datetime.now())
        primero = p.resumen()
        assert primero["seq"] == 7 and len(primero["objetos"]) == 2
        assert len(primero["registrados"]) == 1          # la persona incierta aún sin confirmar
        assert primero["tiempo_respuesta_ms"] is not None and primero["tiempo_respuesta_ms"] >= 0
        p.analizar(jpeg(), seq=8, recibida_ts=time.monotonic(), recibida_hora=datetime.now())
        segundo = p.resumen()
        assert len(segundo["registrados"]) == 1          # confirmada en la segunda imagen

        datos = cliente.get("/api/detecciones", params={"limite": 10}).json()
        por_id = {d["id"]: d for d in datos["detecciones"]}
        botella, persona = por_id[primero["registrados"][0]], por_id[segundo["registrados"][0]]
        assert botella["resultado"] == "requiere_ensenanza" and botella["categoria"] == "objeto"
        assert persona["resultado"] == "incierto" and persona["categoria"] == "persona"
        assert datos["conteos"]["incierto"] >= 1 and datos["total"] >= 2

        r = cliente.get(f"/api/detecciones/{botella['id']}/recorte")
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        assert r.headers["cache-control"] == "no-store"
        assert cliente.get("/api/detecciones", params={"resultado": "otro"}).status_code == 422
        assert cliente.get("/api/detecciones/999999/recorte").status_code == 404
        # las imágenes privadas no se publican como archivos estáticos
        assert cliente.get("/data/imagenes/").status_code == 404


def test_estado_incluye_deteccion():
    with TestClient(app) as cliente:
        det = cliente.get("/api/estado").json()["deteccion"]
        assert det["modelo"] in ("cargando", "listo", "no_disponible", "apagado")
        assert set(det["umbrales"]) == {"minima", "media", "alta"}


@pytest.mark.skipif(not config.DETECCION_MODELO.exists(), reason="falta backend/modelos/yolo11n.onnx")
def test_modelo_real_carga_y_responde_rapido():
    """El modelo YOLO real carga y analiza una imagen VGA (RNF-01: segundos, no minutos)."""
    from app.detector import crear_detector
    detector = crear_detector()
    imagen = Image.new("RGB", (640, 480), (128, 128, 128))
    detector.detectar(imagen)                                  # calentamiento
    inicio = time.perf_counter()
    resultado = detector.detectar(imagen)
    assert isinstance(resultado, list)
    assert time.perf_counter() - inicio < 5
