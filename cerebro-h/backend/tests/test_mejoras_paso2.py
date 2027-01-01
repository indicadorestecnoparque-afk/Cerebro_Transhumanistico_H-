"""Pruebas de las mejoras del paso 2: video fluido, ajustes de imagen, realce para la IA y
cambio a YOLO26n.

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

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image, ImageEnhance  # noqa: E402

from app import ajustes_camara, config  # noqa: E402
from app.camara import camara, extraer_jpegs, url_video, validar_imagen_ligera  # noqa: E402
from app.detector import Objeto, nivel_confianza  # noqa: E402
from app.main import app  # noqa: E402
from app.procesador import Procesador, _calidad, luminancia, realzar_imagen  # noqa: E402


def jpeg(color=(40, 120, 200), tam=(320, 240)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", tam, color).save(buf, "JPEG")
    return buf.getvalue()


def objeto(confianza=0.9, clase=39, etiqueta="botella"):
    return Objeto(clase=clase, etiqueta=etiqueta, categoria="objeto", confianza=confianza,
                  nivel=nivel_confianza(confianza), caja=(0.2, 0.2, 0.6, 0.6))


# ------------------------------------------------------------------ video
def test_extraer_jpegs_de_un_flujo_mjpeg():
    """El video del ESP32 llega en trozos: se arman las imágenes completas aunque se partan."""
    a, b = jpeg((200, 0, 0)), jpeg((0, 200, 0))
    flujo = (b"--frontera\r\nContent-Type: image/jpeg\r\n\r\n" + a + b"\r\n--frontera\r\n\r\n" + b)
    buffer = bytearray()
    imagenes = []
    for i in range(0, len(flujo), 700):                 # trozos de 700 bytes
        buffer.extend(flujo[i:i + 700])
        imagenes += extraer_jpegs(buffer)
    assert imagenes == [a, b]
    assert all(validar_imagen_ligera(x) for x in imagenes)


def test_validacion_ligera_rechaza_imagenes_cortadas():
    completa = jpeg()
    assert validar_imagen_ligera(completa)
    assert not validar_imagen_ligera(completa[: len(completa) // 2])
    assert not validar_imagen_ligera(b"no es una imagen" * 20)


def test_url_del_video_usa_el_puerto_81(monkeypatch):
    monkeypatch.setattr(config, "ESP32_URL", "http://192.168.15.45")
    monkeypatch.setattr(config, "ESP32_URL_VIDEO", "")
    assert url_video() == "http://192.168.15.45:81/stream"
    monkeypatch.setattr(config, "ESP32_URL_VIDEO", "http://otro:8080/video")
    assert url_video() == "http://otro:8080/video"


def test_api_video_entrega_cuadros_mjpeg():
    with TestClient(app) as cliente:
        camara.recibir_imagen(jpeg())
        r = cliente.get("/api/video", params={"maximo": 1})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("multipart/x-mixed-replace")
        assert b"Content-Type: image/jpeg" in r.content and b"\xff\xd8" in r.content


# --------------------------------------------------------- ajustes de imagen
def test_ajustes_se_validan_y_se_traducen_al_esp32():
    a = ajustes_camara.Ajustes(resolucion="vga", calidad="rara", brillo=5, contraste=-9).validar()
    assert (a.resolucion, a.calidad, a.brillo, a.contraste) == ("VGA", "alta", 2, -2)
    parametros = dict(a.parametros_esp32())
    assert parametros["framesize"] == 8 and parametros["quality"] == 10
    assert parametros["brightness"] == 2 and parametros["contrast"] == -2


def test_api_ajustes_guarda_y_restablece():
    with TestClient(app) as cliente:
        r = cliente.post("/api/camara/ajustes", json={"brillo": 2, "calidad": "media", "resolucion": "QVGA"})
        assert r.status_code == 200
        datos = r.json()
        assert datos["ajustes"]["brillo"] == 2 and datos["ajustes"]["calidad"] == "media"
        assert datos["aplicados_en_dispositivo"] is None        # en simulador no hay ESP32
        assert ajustes_camara.ARCHIVO.exists()
        assert cliente.get("/api/camara/ajustes").json()["ajustes"]["resolucion"] == "QVGA"
        datos = cliente.post("/api/camara/ajustes/restablecer").json()
        assert datos["ajustes"]["brillo"] == ajustes_camara.Ajustes().brillo


# ------------------------------------------------------ realce para la IA
def test_realce_aclara_imagenes_oscuras():
    oscura = ImageEnhance.Brightness(Image.radial_gradient("L").convert("RGB")).enhance(0.15)
    assert luminancia(oscura) < 40
    assert luminancia(realzar_imagen(oscura)) > luminancia(oscura) * 2


def test_calidad_prefiere_detecciones_claras():
    assert _calidad([objeto(0.8)]) > _calidad([objeto(0.45), objeto(0.40)])
    assert _calidad([objeto(0.45)]) > _calidad([])


class DetectorSoloConLuz:
    """Detector de prueba: solo «ve» la botella si la imagen tiene suficiente brillo."""
    nombre = "prueba"

    def detectar(self, imagen):
        return [objeto(0.8)] if luminancia(imagen) > 60 else []


def test_segunda_pasada_con_realce_en_imagen_oscura():
    oscura = io.BytesIO()
    ImageEnhance.Brightness(Image.radial_gradient("L").convert("RGB")).enhance(0.2).save(oscura, "JPEG")
    p = Procesador(estado_modelo="listo", detector=DetectorSoloConLuz())
    ajustes_camara.ajustes.realce_ia = True
    p.analizar(oscura.getvalue(), seq=1, recibida_ts=time.monotonic(), recibida_hora=datetime.now())
    assert p.realce_usado and [o.etiqueta for o in p.objetos] == ["botella"]

    ajustes_camara.ajustes.realce_ia = False          # con el realce apagado no la detecta
    p2 = Procesador(estado_modelo="listo", detector=DetectorSoloConLuz())
    p2.analizar(oscura.getvalue(), seq=1, recibida_ts=time.monotonic(), recibida_hora=datetime.now())
    assert not p2.realce_usado and p2.objetos == []
    ajustes_camara.ajustes.realce_ia = True


# ------------------------------------------------------------------ modelo
def test_modelo_por_defecto_es_yolo26n():
    assert config.DETECCION_MODELO.name == "yolo26n.onnx"


@pytest.mark.skipif(not config.DETECCION_MODELO.exists(), reason="falta backend/modelos/yolo26n.onnx")
def test_yolo26n_carga_y_se_identifica():
    from app.detector import crear_detector
    detector = crear_detector()
    assert detector.nombre.startswith("YOLO26n")
    assert isinstance(detector.detectar(Image.new("RGB", (640, 480), (90, 90, 90))), list)


def test_aplicar_ajustes_envia_solo_lo_distinto():
    """Lee /status y envía solo los ajustes que el ESP32 tiene diferentes."""
    import asyncio
    import httpx
    from app.camara import aplicar_ajustes

    a = ajustes_camara.Ajustes()
    actuales = dict(a.parametros_esp32())
    actuales["brightness"] = 0                         # solo el brillo es distinto
    enviados = []

    def responder(peticion):
        if peticion.url.path == "/status":
            return httpx.Response(200, json=actuales)
        enviados.append(dict(peticion.url.params))
        return httpx.Response(200)

    async def correr():
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as cliente:
            return await aplicar_ajustes(cliente, a)

    assert asyncio.run(correr()) == len(a.parametros_esp32())
    assert enviados == [{"var": "brightness", "val": str(a.brillo)}]


def test_registro_se_guarda_en_archivo_del_dia():
    """El registro de la ventana negra queda también en data/registros (no se pierde al cerrarla)."""
    import logging
    from app import registro

    registro.guardar_en_archivo()                       # ya lo hizo main.py: no se duplica
    raiz = logging.getLogger()
    assert sum(m.get_name() == "cerebro_archivo" for m in raiz.handlers) == 1
    logging.getLogger("cerebro").warning("prueba de registro en archivo")
    for m in raiz.handlers:
        m.flush()
    ruta = registro.ruta_de_hoy()
    assert ruta.parent == config.DATA_DIR / "registros"
    assert "prueba de registro en archivo" in ruta.read_text(encoding="utf-8")


def test_registro_conserva_solo_los_ultimos_dias():
    from app import registro
    registro.REGISTROS_DIR.mkdir(parents=True, exist_ok=True)
    viejos = [registro.REGISTROS_DIR / f"registro_2020-01-{d:02d}.log" for d in range(1, 32)]
    for v in viejos:
        v.write_text("x", encoding="utf-8")
    registro.limpiar_antiguos()
    quedan = sorted(registro.REGISTROS_DIR.glob("registro_*.log"))
    assert len(quedan) == registro.DIAS_A_CONSERVAR and not viejos[0].exists()


def test_preparar_consola_no_falla_fuera_de_windows():
    from app import registro
    registro.preparar_consola()
