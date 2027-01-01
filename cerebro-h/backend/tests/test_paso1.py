"""Pruebas del paso 1: conexión, recepción de imágenes y endpoints básicos.

Ejecutar desde backend/:  python -m pytest -q
"""
import io
import os
import tempfile
import time

os.environ["CEREBRO_DATA_DIR"] = tempfile.mkdtemp(prefix="cerebro_test_")
os.environ.setdefault("MODO_CAMARA", "simulador")  # aísla la prueba del backend/.env real
os.environ["SIM_DEMORA_INICIO"] = "0"
os.environ["INTERVALO_CAPTURA"] = "0.2"
os.environ["TIMEOUT_CONEXION"] = "1.0"

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app import camara as modulo_camara  # noqa: E402
from app.camara import Camara, validar_imagen  # noqa: E402
from app.main import app  # noqa: E402


def jpeg(ancho=64, alto=48) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (ancho, alto), (30, 90, 160)).save(buf, "JPEG")
    return buf.getvalue()


def test_validar_imagen():
    assert validar_imagen(jpeg())
    assert not validar_imagen(jpeg()[:200])      # truncada
    assert not validar_imagen(b"")
    assert not validar_imagen(b"no soy una imagen" * 20)


def test_maquina_de_estados():
    c = Camara(modo="push")
    assert c.estado() == "buscando"
    assert c.recibir_imagen(jpeg())
    assert c.estado() == "conectado"
    # sin imágenes más allá del timeout -> sin conexión
    c.ultimo_contacto_ts = time.monotonic() - 10
    assert c.estado() == "sin_conexion"
    c.solicitar_reconexion()
    assert c.estado() == "reconectando"
    # vuelve una imagen -> conectado + aviso de reconexión
    assert c.recibir_imagen(jpeg())
    assert c.estado() == "conectado"
    assert c.aviso_vigente() == {"tipo": "reconexion"}


def test_imagen_danada_conserva_la_ultima():
    c = Camara(modo="push")
    c.recibir_imagen(jpeg())
    seq, frame = c.frame_seq, c.ultimo_frame
    assert not c.recibir_imagen(jpeg()[:150])
    assert c.frame_seq == seq and c.ultimo_frame == frame
    assert c.estado() == "conectado"              # la conexión sigue activa
    assert c.aviso_vigente() == {"tipo": "imagen_danada"}


def test_endpoints_con_simulador():
    with TestClient(app) as cliente:
        assert cliente.get("/api/salud").json()["ok"]
        assert cliente.get("/").status_code == 200
        # esperar a que el simulador entregue imágenes
        for _ in range(30):
            est = cliente.get("/api/estado").json()
            if est["estado"] == "conectado":
                break
            time.sleep(0.1)
        assert est["estado"] == "conectado"
        # (otras pruebas pueden haber registrado detecciones en la misma base de datos temporal)
        assert set(est["conteos"]) == {"memoria", "detecciones"} and est["conteos"]["memoria"] == 0
        r = cliente.get("/api/imagen/actual")
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        assert r.headers["cache-control"] == "no-store"

        # el ESP32 también puede enviar imágenes por POST
        r = cliente.post("/api/esp32/imagen", content=jpeg())
        assert r.json()["valida"] is True
        r = cliente.post("/api/esp32/imagen", content=b"xx")
        assert r.json()["valida"] is False

        # escenario de desconexión -> sin_conexion; reintentar -> reconectando
        assert cliente.post("/api/simulador/escenario", json={"escenario": "sin_conexion", "duracion": 30}).status_code == 200
        time.sleep(1.4)
        assert cliente.get("/api/estado").json()["estado"] == "sin_conexion"
        assert cliente.post("/api/conexion/reintentar").json()["estado"] == "reconectando"
        cliente.post("/api/simulador/escenario", json={"escenario": "normal"})
        time.sleep(0.6)
        est = cliente.get("/api/estado").json()
        assert est["estado"] == "conectado" and est["aviso"] == {"tipo": "reconexion"}

        assert cliente.post("/api/simulador/escenario", json={"escenario": "otro"}).status_code == 422


def test_imagenes_privadas_no_publicadas():
    with TestClient(app) as cliente:
        assert cliente.get("/data/cerebro.db").status_code == 404
        assert cliente.get("/imagenes/x.jpg").status_code == 404
    assert modulo_camara.config.IMAGENES_DIR.exists()


def test_cambiar_modo_camara():
    with TestClient(app) as cliente:
        r = cliente.post("/api/camara/modo", json={"modo": "simulador"})
        assert r.status_code == 200 and r.json()["modo_camara"] == "simulador"
        assert cliente.post("/api/camara/modo", json={"modo": "otro"}).status_code == 422
        assert "modo_configurado" in cliente.get("/api/estado").json()
