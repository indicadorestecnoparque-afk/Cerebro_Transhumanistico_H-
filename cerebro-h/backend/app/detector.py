"""Detección genérica de personas y objetos (RF-04, RF-05; paso 2 del desarrollo).

Adaptador del modelo de detección (Arquitectura, ADR-03; RNF-04): el resto del sistema
solo conoce la interfaz `Detector` y la clase `Objeto`. Hoy se usa YOLO26n preentrenado
(80 categorías del conjunto COCO, enero de 2026) exportado a ONNX y ejecutado con ONNX
Runtime en la CPU, sin PyTorch: es liviano (~11 MB) y rápido en un PC sin tarjeta gráfica.
Para cambiar de modelo basta con escribir otra clase que cumpla `Detector`.
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from PIL import Image

from . import config

log = logging.getLogger("cerebro.detector")

# Nombres en español de las 80 categorías COCO, en el orden del modelo.
ETIQUETAS_ES = [
    "persona", "bicicleta", "carro", "moto", "avión", "bus", "tren", "camión", "bote",
    "semáforo", "hidrante", "señal de pare", "parquímetro", "banca", "pájaro", "gato",
    "perro", "caballo", "oveja", "vaca", "elefante", "oso", "cebra", "jirafa", "mochila",
    "sombrilla", "bolso", "corbata", "maleta", "frisbee", "esquís", "tabla de nieve",
    "pelota", "cometa", "bate de béisbol", "guante de béisbol", "patineta",
    "tabla de surf", "raqueta de tenis", "botella", "copa de vino", "taza", "tenedor",
    "cuchillo", "cuchara", "tazón", "banano", "manzana", "sándwich", "naranja", "brócoli",
    "zanahoria", "perro caliente", "pizza", "dona", "pastel", "silla", "sofá", "planta",
    "cama", "mesa de comedor", "inodoro", "televisor", "portátil", "mouse", "control remoto",
    "teclado", "celular", "microondas", "horno", "tostadora", "lavaplatos", "nevera",
    "libro", "reloj", "florero", "tijeras", "oso de peluche", "secador de pelo",
    "cepillo de dientes",
]


@dataclass
class Objeto:
    """Una detección dentro de la imagen."""
    clase: int              # índice COCO (0 = persona)
    etiqueta: str           # nombre en español: "persona", "botella"...
    categoria: str          # etiqueta genérica de RF-04: "persona" u "objeto"
    confianza: float        # 0..1
    nivel: str              # RF-05: "alta" | "media" | "baja"
    caja: tuple[float, float, float, float]   # x1, y1, x2, y2 normalizados (0..1)
    memoria: dict | None = None   # paso 3: elemento de la memoria que más se parece (o None)

    @property
    def incierto(self) -> bool:
        return self.nivel == "baja"

    def como_dict(self) -> dict:
        d = asdict(self)
        d["confianza"] = round(self.confianza, 3)
        d["caja"] = [round(v, 4) for v in self.caja]
        d["incierto"] = self.incierto
        return d


def nivel_confianza(valor: float) -> str:
    """Rangos de RF-05 (ajustables en .env): alta ≥ 0,70 · media ≥ 0,50 · baja = incierto."""
    if valor >= config.CONFIANZA_ALTA:
        return "alta"
    if valor >= config.CONFIANZA_MEDIA:
        return "media"
    return "baja"


class Detector(Protocol):
    nombre: str

    def detectar(self, imagen: Image.Image) -> list[Objeto]: ...


# --------------------------------------------------------------------- utilidades
def preparar(imagen: Image.Image, tamano: int) -> tuple[np.ndarray, float, float, float]:
    """Redimensiona conservando la proporción y rellena con gris hasta un cuadro de lado
    múltiplo de 32 (letterbox). Devuelve el tensor 1x3xHxW y la escala y el relleno usados."""
    tamano = max(32, int(round(tamano / 32)) * 32)
    imagen = imagen.convert("RGB")
    ancho, alto = imagen.size
    escala = min(tamano / ancho, tamano / alto)
    nuevo_ancho, nuevo_alto = max(1, round(ancho * escala)), max(1, round(alto * escala))
    lienzo = Image.new("RGB", (tamano, tamano), (114, 114, 114))
    relleno_x, relleno_y = (tamano - nuevo_ancho) // 2, (tamano - nuevo_alto) // 2
    lienzo.paste(imagen.resize((nuevo_ancho, nuevo_alto), Image.BILINEAR), (relleno_x, relleno_y))
    tensor = np.asarray(lienzo, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    return np.ascontiguousarray(tensor), escala, relleno_x, relleno_y


def _iou(caja: np.ndarray, otras: np.ndarray) -> np.ndarray:
    x1 = np.maximum(caja[0], otras[:, 0]); y1 = np.maximum(caja[1], otras[:, 1])
    x2 = np.minimum(caja[2], otras[:, 2]); y2 = np.minimum(caja[3], otras[:, 3])
    interseccion = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = (caja[2] - caja[0]) * (caja[3] - caja[1])
    areas = (otras[:, 2] - otras[:, 0]) * (otras[:, 3] - otras[:, 1])
    return interseccion / np.maximum(area + areas - interseccion, 1e-9)


def suprimir_duplicados(cajas: np.ndarray, puntajes: np.ndarray, clases: np.ndarray,
                        umbral_iou: float) -> list[int]:
    """Non-Maximum Suppression por clase: quita cajas repetidas sobre el mismo elemento."""
    conservar: list[int] = []
    for clase in np.unique(clases):
        indices = np.where(clases == clase)[0]
        indices = indices[np.argsort(-puntajes[indices])]
        while indices.size:
            mejor = indices[0]
            conservar.append(int(mejor))
            if indices.size == 1:
                break
            restantes = indices[1:]
            indices = restantes[_iou(cajas[mejor], cajas[restantes]) < umbral_iou]
    conservar.sort(key=lambda i: -puntajes[i])
    return conservar


def interpretar_salida(salida: np.ndarray, escala: float, relleno_x: float, relleno_y: float,
                       ancho: int, alto: int, confianza_minima: float, umbral_iou: float,
                       maximo: int) -> list[Objeto]:
    """Convierte la salida cruda de YOLO (1 x 84 x N: cx, cy, w, h y 80 puntajes) en objetos."""
    pred = salida[0].T                       # N x 84
    puntajes_clase = pred[:, 4:]
    clases = puntajes_clase.argmax(axis=1)
    puntajes = puntajes_clase[np.arange(len(pred)), clases]
    filtro = puntajes >= confianza_minima
    if not filtro.any():
        return []
    pred, clases, puntajes = pred[filtro], clases[filtro], puntajes[filtro]
    cx, cy, w, h = pred[:, 0], pred[:, 1], pred[:, 2], pred[:, 3]
    cajas = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1)
    cajas[:, [0, 2]] = (cajas[:, [0, 2]] - relleno_x) / escala
    cajas[:, [1, 3]] = (cajas[:, [1, 3]] - relleno_y) / escala
    cajas[:, [0, 2]] = cajas[:, [0, 2]].clip(0, ancho)
    cajas[:, [1, 3]] = cajas[:, [1, 3]].clip(0, alto)

    objetos = []
    for i in suprimir_duplicados(cajas, puntajes, clases, umbral_iou)[:maximo]:
        x1, y1, x2, y2 = cajas[i]
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue
        clase = int(clases[i])
        confianza = float(puntajes[i])
        objetos.append(Objeto(
            clase=clase,
            etiqueta=ETIQUETAS_ES[clase] if clase < len(ETIQUETAS_ES) else f"clase {clase}",
            categoria="persona" if clase == 0 else "objeto",
            confianza=confianza,
            nivel=nivel_confianza(confianza),
            caja=(float(x1 / ancho), float(y1 / alto), float(x2 / ancho), float(y2 / alto)),
        ))
    return objetos


# ------------------------------------------------------------------- YOLO + ONNX
class DetectorYoloOnnx:
    """YOLO (COCO, preentrenado; YOLO26n por defecto) ejecutado con ONNX Runtime en la CPU.
    Sirve para YOLO11n y YOLO26n: los dos se exportan con la misma salida (1 x 84 x N)."""

    def __init__(self, ruta_modelo: Path | str, tamano: int = 480, hilos: int = 2):
        import onnxruntime as ort   # importación diferida: el servidor arranca aunque falte

        ruta_modelo = Path(ruta_modelo)
        if not ruta_modelo.exists():
            raise FileNotFoundError(f"No se encontró el modelo {ruta_modelo}")
        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = max(1, hilos)
        opciones.inter_op_num_threads = 1
        opciones.log_severity_level = 3
        self.sesion = ort.InferenceSession(str(ruta_modelo), sess_options=opciones,
                                           providers=["CPUExecutionProvider"])
        self.entrada = self.sesion.get_inputs()[0].name
        self.tamano = tamano
        nombre = ruta_modelo.stem.replace("yolo", "YOLO")          # yolo26n -> YOLO26n
        self.nombre = f"{nombre} · ONNX Runtime {ort.__version__} · {tamano} px"

    def detectar(self, imagen: Image.Image) -> list[Objeto]:
        tensor, escala, rx, ry = preparar(imagen, self.tamano)
        salida = self.sesion.run(None, {self.entrada: tensor})[0]
        return interpretar_salida(
            salida, escala, rx, ry, imagen.width, imagen.height,
            confianza_minima=config.CONFIANZA_MINIMA, umbral_iou=config.DETECCION_IOU,
            maximo=config.DETECCION_MAXIMO,
        )


def crear_detector() -> Detector:
    """Fábrica del adaptador: aquí se decide qué modelo usa el sistema."""
    return DetectorYoloOnnx(config.DETECCION_MODELO, tamano=config.DETECCION_TAMANO,
                            hilos=config.DETECCION_HILOS)
