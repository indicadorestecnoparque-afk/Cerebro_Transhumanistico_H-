"""Pruebas del paso 3: memoria por semejanza (RF-08, RF-09, RF-10, RF-12, RNF-05).

Ejecutar desde backend/:  python -m pytest -q
"""
import io
import sqlite3
import time
from datetime import datetime

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config, database
from app.detector import Objeto, nivel_confianza
from app.main import app
from app.memoria import Memoria, memoria as memoria_global
from app.procesador import procesador
from app.semejanza import Huellas, normalizar, semejanza


def vec(*valores) -> np.ndarray:
    v = np.zeros(512, np.float32)
    v[:len(valores)] = valores
    return normalizar(v)


def girar(base: np.ndarray, angulo_cos: float, eje: int = 7) -> np.ndarray:
    """Vector con semejanza exacta `angulo_cos` respecto a `base` (que vive en los primeros ejes)."""
    otro = np.zeros(512, np.float32)
    otro[eje] = 1
    return normalizar(angulo_cos * base + np.sqrt(1 - angulo_cos ** 2) * otro)


def foto(color=(200, 30, 30), tam=(64, 64)) -> Image.Image:
    return Image.new("RGB", tam, color)


def objeto(clase=39, etiqueta="botella", confianza=0.9, caja=(0.2, 0.2, 0.6, 0.8)):
    return Objeto(clase=clase, etiqueta=etiqueta, categoria="persona" if clase == 0 else "objeto",
                  confianza=confianza, nivel=nivel_confianza(confianza), caja=caja)


@pytest.fixture()
def memoria_limpia():
    database.inicializar()
    with database.sesion() as con:
        con.execute("DELETE FROM huellas")
        con.execute("DELETE FROM elementos_memoria")
    m = Memoria()
    m.recargar()
    return m


# ---------------------------------------------------------------- comparación (RF-09, RF-12)
def test_niveles_reconocido_parecido_nuevo(memoria_limpia):
    m = memoria_limpia
    base = vec(1, 0, 0)
    taza = m.ensenar("Mi taza", "objeto", "taza", foto(), Huellas(apariencia=base))
    r = m.comparar(Huellas(apariencia=girar(base, 0.95)), "objeto")
    assert r.elemento_id == taza and r.nivel == "reconocido" and r.por == "apariencia"
    medio = (config.SEMEJANZA_OBJETO_MINIMA + config.SEMEJANZA_OBJETO_RECONOCER) / 2
    assert m.comparar(Huellas(apariencia=girar(base, medio)), "objeto").nivel == "parecido"
    assert m.comparar(Huellas(apariencia=girar(base, config.SEMEJANZA_OBJETO_MINIMA - 0.05)), "objeto") is None
    # una persona nunca se compara con un objeto
    assert m.comparar(Huellas(apariencia=base), "persona") is None


def test_elige_el_mas_parecido(memoria_limpia):
    m = memoria_limpia
    a = m.ensenar("Taza roja", "objeto", "taza", foto(), Huellas(apariencia=vec(1, 0, 0)))
    b = m.ensenar("Taza azul", "objeto", "taza", foto(), Huellas(apariencia=vec(0, 1, 0)))
    assert m.comparar(Huellas(apariencia=vec(0.1, 1, 0)), "objeto").elemento_id == b
    assert m.comparar(Huellas(apariencia=vec(1, 0.1, 0)), "objeto").elemento_id == a


def test_en_personas_manda_el_rostro(memoria_limpia):
    m = memoria_limpia
    ropa, cara = vec(1, 0, 0), vec(0, 0, 0, 1)
    jhonny = m.ensenar("Jhonny", "persona", "persona", foto(), Huellas(apariencia=ropa, rostro=cara))
    # Cambió de ropa, pero la cara coincide: reconocido por el rostro
    r = m.comparar(Huellas(apariencia=vec(0, 1, 0), rostro=girar(cara, 0.6, eje=9)), "persona")
    assert r.elemento_id == jhonny and r.nivel == "reconocido" and r.por == "rostro"
    # Misma ropa pero OTRA cara: la ropa no basta
    assert m.comparar(Huellas(apariencia=ropa, rostro=vec(0, 0, 0, 0, 0, 1)), "persona") is None
    # Sin cara visible: se decide por la apariencia
    r = m.comparar(Huellas(apariencia=girar(ropa, 0.95)), "persona")
    assert r.elemento_id == jhonny and r.por == "apariencia"


def test_la_memoria_se_enriquece_con_limite(memoria_limpia, monkeypatch):
    """RF-08: las vistas nuevas se acumulan; las automáticas más viejas salen primero."""
    m = memoria_limpia
    monkeypatch.setattr(config, "HUELLAS_MAXIMO", 3)
    eid = m.ensenar("Termo", "objeto", "botella", foto(), Huellas(apariencia=vec(1, 0, 0)))
    for i in range(5):
        m.agregar_vista(eid, Huellas(apariencia=girar(vec(1, 0, 0), 0.9, eje=10 + i)), "automatico")
    with database.sesion() as con:
        filas = con.execute("SELECT origen FROM huellas WHERE elemento_id = ?", (eid,)).fetchall()
    assert len(filas) == 3 and [f["origen"] for f in filas].count("ensenanza") == 1


def test_base_de_datos_anterior_se_actualiza(tmp_path, monkeypatch):
    """Una base del paso 2 (sin las columnas nuevas) se completa sola al arrancar."""
    ruta = tmp_path / "vieja.db"
    con = sqlite3.connect(ruta)
    con.executescript("""
        CREATE TABLE elementos_memoria (id INTEGER PRIMARY KEY, nombre TEXT NOT NULL,
            categoria TEXT NOT NULL, descripcion TEXT, caracteristicas TEXT, huella BLOB,
            imagen_ruta TEXT, creado_en TEXT, ultima_deteccion TEXT);
        CREATE TABLE detecciones (id INTEGER PRIMARY KEY, etiqueta TEXT NOT NULL, categoria TEXT NOT NULL,
            resultado TEXT NOT NULL, confianza REAL NOT NULL, imagen_ruta TEXT, elemento_id INTEGER,
            fecha_hora TEXT NOT NULL);""")
    con.close()
    monkeypatch.setattr(database, "DB_PATH", ruta)
    database.inicializar()
    con = sqlite3.connect(ruta)
    assert "semejanza" in {f[1] for f in con.execute("PRAGMA table_info(detecciones)")}
    assert {"clase", "veces_visto"} <= {f[1] for f in con.execute("PRAGMA table_info(elementos_memoria)")}
    con.close()


# ---------------------------------------------------------------- recorrido por la API
class DetectorFalso:
    nombre = "falso"

    def __init__(self):
        self.objetos = []

    def detectar(self, imagen):
        return [Objeto(**{**o.__dict__, "memoria": None}) for o in self.objetos]


class MotorFalso:
    """Huella = color medio del recorte (así dos imágenes del mismo color «se parecen»)."""
    nombre = "falso"

    def calcular(self, recorte, categoria):
        r, g, b = np.asarray(recorte.convert("RGB"), np.float32).reshape(-1, 3).mean(0)
        return Huellas(apariencia=vec(r, g, b, 1.0))


def jpeg(color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 240), color).save(buf, "JPEG", quality=95)
    return buf.getvalue()


@pytest.fixture()
def sistema(monkeypatch, memoria_limpia):
    monkeypatch.setattr(config, "DETECCION_ACTIVA", False)       # sin el ciclo automático
    monkeypatch.setattr(config, "RECONOCER_INTERVALO", 0)         # comparar en cada imagen
    detector = DetectorFalso()
    monkeypatch.setattr(procesador, "detector", detector)
    monkeypatch.setattr(procesador, "estado_modelo", "listo")
    monkeypatch.setattr(procesador, "motor", MotorFalso())
    monkeypatch.setattr(procesador, "estado_memoria", "listo")
    monkeypatch.setattr(procesador, "_reloj", 0.0)
    monkeypatch.setattr(procesador, "_ultimo_analisis", None)
    procesador._ultimo_visto.clear()
    procesador._clases_previas.clear()
    procesador.olvidar_cache()
    memoria_global.recargar()
    with TestClient(app) as cliente:
        yield cliente, detector


def analizar(seq, color):
    procesador.analizar(jpeg(color), seq, time.monotonic(), datetime.now())
    return procesador.resumen()


def test_ensenar_y_reconocer_por_api(sistema):
    """RF-09/RF-10: se enseña un elemento y la siguiente vez aparece con su nombre."""
    cliente, detector = sistema
    detector.objetos = [objeto()]
    r = analizar(100, (180, 40, 40))
    assert r["objetos"][0]["memoria"] is None and r["memoria"]["elementos"] == 0

    prep = cliente.post("/api/memoria/preparar", json={"seq": 100, "indice": 0})
    assert prep.status_code == 201 and prep.json()["categoria"] == "objeto"
    token = prep.json()["token"]
    assert cliente.get(f"/api/memoria/preparar/{token}/foto").headers["content-type"] == "image/jpeg"
    for seq in range(101, 115):                                     # la imagen sigue cambiando
        analizar(seq, (180, 40, 40))
    nuevo = cliente.post("/api/memoria", json={"nombre": "Termo rojo", "descripcion": "De Jhonny", "token": token})
    assert nuevo.status_code == 201
    elemento = nuevo.json()
    assert elemento["nombre"] == "Termo rojo" and elemento["clase"] == "botella"
    assert elemento["huellas"]["apariencia"] == 1 and elemento["tiene_foto"]

    r = analizar(200, (182, 42, 40))
    m = r["objetos"][0]["memoria"]
    assert m and m["nombre"] == "Termo rojo" and m["nivel"] == "reconocido"
    assert r["memoria"]["elementos"] == 1

    # Se va más de REGISTRO_PAUSA_SEG y vuelve: queda registrado como «reconocido» con su nombre
    detector.objetos = []
    for s in range(201, 204):
        analizar(s, (0, 0, 0))
    procesador._reloj += config.REGISTRO_PAUSA_SEG + 1            # pasan más de 15 s sin verlo
    detector.objetos = [objeto()]
    analizar(300, (181, 41, 40))
    historial = cliente.get("/api/detecciones", params={"resultado": "reconocido"}).json()["detecciones"]
    assert historial and historial[0]["etiqueta"] == "Termo rojo" and historial[0]["elemento_id"] == elemento["id"]
    assert historial[0]["semejanza"] >= config.SEMEJANZA_OBJETO_RECONOCER
    assert cliente.get(f"/api/memoria/{elemento['id']}").json()["veces_visto"] == 1

    # Un color muy distinto no se confunde (RF-12: requiere enseñanza)
    r = analizar(400, (20, 200, 30))
    assert r["objetos"][0]["memoria"] is None


def test_confirmar_editar_y_olvidar(sistema):
    cliente, detector = sistema
    detector.objetos = [objeto()]
    analizar(10, (30, 30, 200))
    token = cliente.post("/api/memoria/preparar", json={"seq": 10, "indice": 0}).json()["token"]
    eid = cliente.post("/api/memoria", json={"nombre": "Taza azul", "token": token}).json()["id"]

    analizar(11, (60, 40, 200))                                     # otra vista del mismo elemento
    r = cliente.post(f"/api/memoria/{eid}/vistas", json={"seq": 11, "indice": 0})
    assert r.status_code == 201 and r.json()["huellas"]["apariencia"] == 2

    assert cliente.patch(f"/api/memoria/{eid}", json={"nombre": "Taza del SENA"}).json()["nombre"] == "Taza del SENA"
    assert cliente.delete(f"/api/memoria/{eid}").json() == {"borrado": eid}
    assert cliente.get("/api/memoria").json()["total"] == 0
    assert cliente.get(f"/api/memoria/{eid}").status_code == 404
    assert not (config.MEMORIA_DIR / str(eid)).exists()


def test_errores_de_ensenanza(sistema):
    cliente, detector = sistema
    detector.objetos = [objeto(confianza=0.35)]                    # incierto
    analizar(50, (90, 90, 90))
    assert cliente.post("/api/memoria/preparar", json={"seq": 50, "indice": 0}).status_code == 422
    assert cliente.post("/api/memoria/preparar", json={"seq": 9999, "indice": 0}).status_code == 409
    r = cliente.post("/api/memoria", json={"nombre": "X", "token": "no-existe"})
    assert r.status_code == 409
    assert cliente.post("/api/memoria", json={"nombre": "", "seq": 50, "indice": 0}).status_code == 422


def test_fotos_de_la_memoria_son_privadas(sistema):
    """RNF-05: la foto de referencia solo sale por la API, nunca como archivo público."""
    cliente, detector = sistema
    detector.objetos = [objeto()]
    analizar(70, (120, 20, 120))
    token = cliente.post("/api/memoria/preparar", json={"seq": 70, "indice": 0}).json()["token"]
    eid = cliente.post("/api/memoria", json={"nombre": "Libro", "token": token}).json()["id"]
    assert cliente.get(f"/api/memoria/{eid}/foto").status_code == 200
    assert cliente.get(f"/data/imagenes/memoria/{eid}/referencia.jpg").status_code == 404
    assert cliente.get("/api/estado").json()["conteos"]["memoria"] == 1


# ---------------------------------------------------------------- modelos reales
def test_modelos_reales_de_huella():
    """CLIP y el modelo facial cargan y dan huellas de 512 números normalizadas."""
    from app.semejanza import crear_motor
    motor = crear_motor()
    assert "CLIP" in motor.nombre and motor.rostro is not None
    a = motor.apariencia.huella(Image.new("RGB", (200, 300), (200, 40, 40)))
    b = motor.apariencia.huella(Image.new("RGB", (210, 310), (205, 45, 40)))
    c = motor.apariencia.huella(Image.linear_gradient("L").convert("RGB"))
    assert a.shape == (512,) and abs(float(np.linalg.norm(a)) - 1) < 1e-3
    assert semejanza(a, b) > semejanza(a, c)
    assert motor.rostro.huella_principal(Image.new("RGB", (200, 300), (128, 128, 128))) is None
