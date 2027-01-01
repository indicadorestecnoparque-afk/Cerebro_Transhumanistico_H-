"""Simulador del ESP32-S3-CAM.

Permite desarrollar y probar todo el aplicativo sin el dispositivo físico.
- Si hay fotos (.jpg/.png) en `data/simulador/`, las va rotando como si fueran la cámara.
- Si no hay fotos, genera una imagen sintética con la fecha y la hora.

Escenarios (para probar P01 y P07 sin desconectar nada de verdad):
    normal        -> envía imágenes
    sin_conexion  -> deja de enviar imágenes durante `duracion` segundos
    modo_ap       -> simula que el dispositivo está en modo punto de acceso
    imagen_danada -> envía UNA imagen truncada y vuelve a normal
"""
import io
import math
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import config

ESCENARIOS = ("normal", "sin_conexion", "modo_ap", "imagen_danada")
EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp"}
ANCHO, ALTO = 800, 600


def _fuente(tam: int):
    for nombre in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(nombre, tam)
        except OSError:
            continue
    return ImageFont.load_default()


class Simulador:
    direccion = "simulador (sin ESP32)"

    def __init__(self) -> None:
        self.inicio = time.monotonic()
        self.escenario = "normal"
        self.escenario_hasta = 0.0
        self.indice = 0
        self._cache: dict[Path, Image.Image] = {}

    # ---------------------------------------------------------------- control
    def fijar_escenario(self, nombre: str, duracion: float = 20.0) -> None:
        if nombre not in ESCENARIOS:
            raise ValueError(f"Escenario no válido: {nombre}")
        self.escenario = nombre
        self.escenario_hasta = time.monotonic() + duracion if nombre == "sin_conexion" else 0.0
        self.inicio = 0  # ya no aplicar la demora inicial

    # ----------------------------------------------------------------- imagen
    def siguiente(self) -> bytes | None:
        """Devuelve los bytes JPEG de la siguiente imagen, o None si "no hay conexión"."""
        ahora = time.monotonic()
        if self.inicio and ahora - self.inicio < config.SIM_DEMORA_INICIO:
            return None                                   # buscando dispositivo...
        if self.escenario == "sin_conexion":
            if ahora < self.escenario_hasta:
                return None
            self.escenario = "normal"
        if self.escenario == "modo_ap":
            return None
        datos = self._imagen()
        if self.escenario == "imagen_danada":
            self.escenario = "normal"
            return datos[: len(datos) // 3]               # JPEG truncado a propósito
        return datos

    def _fotos(self) -> list[Path]:
        return sorted(p for p in config.SIMULADOR_DIR.iterdir() if p.suffix.lower() in EXTENSIONES)

    def _imagen(self) -> bytes:
        fotos = self._fotos()
        if fotos:
            ruta = fotos[(self.indice // 5) % len(fotos)]   # cada foto se "ve" ~5 capturas
            if ruta not in self._cache:
                img = Image.open(ruta).convert("RGB")
                img.thumbnail((1024, 768))
                self._cache[ruta] = img
            img = self._cache[ruta].copy()
        else:
            img = self._sintetica()
        self.indice += 1
        dib = ImageDraw.Draw(img)
        dib.rounded_rectangle([12, img.height - 40, 150, img.height - 12], radius=8, fill=(16, 36, 58))
        dib.text((24, img.height - 35), "SIMULADOR", fill=(255, 255, 255), font=_fuente(16))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=80)
        return buf.getvalue()

    def _sintetica(self) -> Image.Image:
        img = Image.new("RGB", (ANCHO, ALTO))
        dib = ImageDraw.Draw(img)
        for y in range(ALTO):                       # degradado azul oscuro
            t = y / ALTO
            dib.line([(0, y), (ANCHO, y)], fill=(int(16 + 20 * t), int(36 + 40 * t), int(58 + 70 * t)))
        x = ANCHO / 2 + math.sin(self.indice / 4) * 220
        dib.ellipse([x - 60, 230, x + 60, 350], fill=(34, 199, 216))
        dib.text((40, 470), "Cerebro H+ · Cámara simulada", fill=(255, 255, 255), font=_fuente(30))
        dib.text((40, 512), "Agregue fotos en data/simulador/ para ver imágenes reales",
                 fill=(180, 200, 220), font=_fuente(18))
        return img
