"""Huellas para la memoria por semejanza (paso 3 · RF-09, RNF-04).

Una «huella» es un vector de 512 números que resume cómo se ve algo. Dos huellas parecidas
dan una semejanza cercana a 1 (producto punto de vectores normalizados).

- Apariencia (objetos y personas): CLIP ViT-B/32 de OpenCLIP (pesos LAION-400M), exportado
  a ONNX con los pesos a 4 bits (74 MB, ~0,1 s por recorte).
- Rostro (solo personas): detector SCRFD-500M + huella ArcFace MobileFaceNet de InsightFace
  (buffalo_s). Reconoce a la persona aunque cambie de ropa.

Todo corre en la CPU con ONNX Runtime, sin internet.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from . import config

log = logging.getLogger("cerebro.semejanza")

DIMENSION = 512
CLIP_TAMANO = 224
CLIP_MEDIA = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
CLIP_DESV = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
# Posición de ojos, nariz y comisuras en la cara alineada de 112x112 que espera ArcFace
PLANTILLA_ARCFACE = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                              [41.5493, 92.3655], [70.7299, 92.2041]], np.float32)


def normalizar(vector: np.ndarray) -> np.ndarray:
    vector = np.asarray(vector, np.float32).reshape(-1)
    norma = float(np.linalg.norm(vector))
    return vector / norma if norma > 0 else vector


def semejanza(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(normalizar(a), normalizar(b)))


def a_bytes(vector: np.ndarray) -> bytes:
    return normalizar(vector).astype(np.float32).tobytes()


def de_bytes(datos: bytes) -> np.ndarray:
    return np.frombuffer(datos, dtype=np.float32).copy()


def _sesion(ruta: Path):
    import onnxruntime as ort
    opciones = ort.SessionOptions()
    opciones.intra_op_num_threads = max(1, config.DETECCION_HILOS)
    opciones.log_severity_level = 3
    return ort.InferenceSession(str(ruta), sess_options=opciones, providers=["CPUExecutionProvider"])


# ----------------------------------------------------------------------- apariencia
class CodificadorApariencia:
    """Huella CLIP de un recorte (persona u objeto)."""

    def __init__(self, ruta: Path):
        self.sesion = _sesion(ruta)
        self.entrada = self.sesion.get_inputs()[0].name

    @staticmethod
    def preparar(imagen: Image.Image) -> np.ndarray:
        imagen = imagen.convert("RGB")
        ancho, alto = imagen.size
        escala = CLIP_TAMANO / max(1, min(ancho, alto))
        imagen = imagen.resize((max(CLIP_TAMANO, round(ancho * escala)), max(CLIP_TAMANO, round(alto * escala))),
                               Image.BICUBIC)
        ancho, alto = imagen.size
        izq, arr = (ancho - CLIP_TAMANO) // 2, (alto - CLIP_TAMANO) // 2
        imagen = imagen.crop((izq, arr, izq + CLIP_TAMANO, arr + CLIP_TAMANO))
        datos = (np.asarray(imagen, np.float32) / 255.0 - CLIP_MEDIA) / CLIP_DESV
        return datos.transpose(2, 0, 1)[None].astype(np.float32)

    def huella(self, imagen: Image.Image) -> np.ndarray:
        salida = self.sesion.run(None, {self.entrada: self.preparar(imagen)})[0]
        return normalizar(salida[0])


# ----------------------------------------------------------------------- rostro
@dataclass
class Rostro:
    caja: tuple[float, float, float, float]   # x1, y1, x2, y2 en píxeles de la imagen dada
    puntos: np.ndarray                          # 5 x 2: ojos, nariz, comisuras
    puntaje: float

    @property
    def ancho(self) -> float:
        return self.caja[2] - self.caja[0]


def _matriz_similitud(origen: np.ndarray, destino: np.ndarray) -> np.ndarray:
    """Transformación de similitud (escala, giro y traslado) que lleva `origen` a `destino`
    con mínimos cuadrados (método de Umeyama). Devuelve una matriz 2 x 3."""
    media_o, media_d = origen.mean(0), destino.mean(0)
    o, d = origen - media_o, destino - media_d
    cov = d.T @ o / len(origen)
    u, s, vt = np.linalg.svd(cov)
    signo = np.eye(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        signo[1, 1] = -1
    rot = u @ signo @ vt
    escala = np.trace(np.diag(s) @ signo) / max(1e-9, o.var(0).sum())
    tras = media_d - escala * rot @ media_o
    return np.hstack([escala * rot, tras[:, None]])


class AnalizadorRostro:
    """Encuentra el rostro en el recorte de una persona y calcula su huella ArcFace."""

    TAMANO = 320          # el recorte de una persona se analiza a 320 px (rápido)
    PASOS = (8, 16, 32)
    ANCLAS = 2
    UMBRAL = 0.5
    ANCHO_MINIMO = 20     # px: una cara más pequeña no da una huella fiable

    def __init__(self, ruta_deteccion: Path, ruta_huella: Path):
        self.detector = _sesion(ruta_deteccion)
        self.codificador = _sesion(ruta_huella)
        self.entrada_det = self.detector.get_inputs()[0].name
        self.entrada_cod = self.codificador.get_inputs()[0].name
        self._centros: dict = {}

    def _anclas(self, alto: int, ancho: int, paso: int) -> np.ndarray:
        clave = (alto, ancho, paso)
        if clave not in self._centros:
            ys, xs = np.mgrid[:alto, :ancho]
            centros = (np.stack([xs, ys], -1).reshape(-1, 2) * paso).astype(np.float32)
            self._centros[clave] = np.repeat(centros, self.ANCLAS, axis=0)
        return self._centros[clave]

    def detectar(self, imagen: Image.Image) -> list[Rostro]:
        imagen = imagen.convert("RGB")
        escala = self.TAMANO / max(imagen.size)
        nuevo = (max(1, round(imagen.width * escala)), max(1, round(imagen.height * escala)))
        lienzo = Image.new("RGB", (self.TAMANO, self.TAMANO))
        lienzo.paste(imagen.resize(nuevo, Image.BILINEAR), (0, 0))
        datos = (np.asarray(lienzo, np.float32) - 127.5) / 128.0
        salidas = self.detector.run(None, {self.entrada_det: datos.transpose(2, 0, 1)[None]})
        n = len(self.PASOS)
        cajas, puntajes, puntos = [], [], []
        for i, paso in enumerate(self.PASOS):
            p = salidas[i].reshape(-1)
            dist = salidas[i + n].reshape(-1, 4) * paso
            kps = salidas[i + 2 * n].reshape(-1, 10) * paso
            centros = self._anclas(self.TAMANO // paso, self.TAMANO // paso, paso)
            elegidos = np.where(p >= self.UMBRAL)[0]
            if not len(elegidos):
                continue
            c = centros[elegidos]
            d = dist[elegidos]
            cajas.append(np.stack([c[:, 0] - d[:, 0], c[:, 1] - d[:, 1], c[:, 0] + d[:, 2], c[:, 1] + d[:, 3]], 1))
            puntajes.append(p[elegidos])
            puntos.append(kps[elegidos].reshape(-1, 5, 2) + c[:, None, :])
        if not cajas:
            return []
        cajas, puntajes, puntos = np.concatenate(cajas), np.concatenate(puntajes), np.concatenate(puntos)
        orden = _nms(cajas, puntajes, 0.4)
        return [Rostro(tuple(float(v) for v in cajas[i] / escala), puntos[i] / escala, float(puntajes[i]))
                for i in orden]

    def huella(self, imagen: Image.Image, rostro: Rostro) -> np.ndarray:
        """Alinea la cara a la plantilla de 112x112 y calcula su huella."""
        m = _matriz_similitud(rostro.puntos.astype(np.float32), PLANTILLA_ARCFACE)
        inversa = np.linalg.inv(np.vstack([m, [0, 0, 1]]))[:2]   # PIL pide destino -> origen
        cara = imagen.convert("RGB").transform((112, 112), Image.AFFINE, inversa.reshape(-1).tolist(),
                                               resample=Image.BILINEAR)
        datos = (np.asarray(cara, np.float32) - 127.5) / 127.5
        salida = self.codificador.run(None, {self.entrada_cod: datos.transpose(2, 0, 1)[None]})[0]
        return normalizar(salida[0])

    def huella_principal(self, imagen: Image.Image) -> np.ndarray | None:
        """Huella del rostro más grande del recorte, o None si no se ve una cara clara."""
        rostros = [r for r in self.detectar(imagen) if r.ancho >= self.ANCHO_MINIMO]
        if not rostros:
            return None
        return self.huella(imagen, max(rostros, key=lambda r: r.ancho * r.puntaje))


def _nms(cajas: np.ndarray, puntajes: np.ndarray, umbral: float) -> list[int]:
    orden = puntajes.argsort()[::-1]
    quedan = []
    while len(orden):
        i = orden[0]
        quedan.append(int(i))
        x1 = np.maximum(cajas[i, 0], cajas[orden[1:], 0])
        y1 = np.maximum(cajas[i, 1], cajas[orden[1:], 1])
        x2 = np.minimum(cajas[i, 2], cajas[orden[1:], 2])
        y2 = np.minimum(cajas[i, 3], cajas[orden[1:], 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        area = lambda c: (c[..., 2] - c[..., 0]) * (c[..., 3] - c[..., 1])  # noqa: E731
        iou = inter / (area(cajas[i]) + area(cajas[orden[1:]]) - inter + 1e-9)
        orden = orden[1:][iou < umbral]
    return quedan


# ----------------------------------------------------------------------- motor
@dataclass
class Huellas:
    apariencia: np.ndarray | None = None
    rostro: np.ndarray | None = None


class MotorHuellas:
    """Calcula las huellas de un recorte según su categoría."""

    def __init__(self, apariencia: CodificadorApariencia, rostro: AnalizadorRostro | None):
        self.apariencia = apariencia
        self.rostro = rostro
        partes = ["CLIP ViT-B/32 (4 bits)"]
        if rostro:
            partes.append("rostro ArcFace")
        self.nombre = " + ".join(partes)

    def calcular(self, recorte: Image.Image, categoria: str) -> Huellas:
        h = Huellas(apariencia=self.apariencia.huella(recorte))
        if categoria == "persona" and self.rostro is not None:
            try:
                h.rostro = self.rostro.huella_principal(recorte)
            except Exception:
                log.exception("No se pudo analizar el rostro")
        return h


def crear_motor() -> MotorHuellas:
    apariencia = CodificadorApariencia(config.MODELO_HUELLA)
    rostro = None
    if config.ROSTRO_ACTIVO and config.MODELO_ROSTRO_DETECCION.is_file() and config.MODELO_ROSTRO_HUELLA.is_file():
        rostro = AnalizadorRostro(config.MODELO_ROSTRO_DETECCION, config.MODELO_ROSTRO_HUELLA)
    return MotorHuellas(apariencia, rostro)
