"""Ajustes de imagen del dispositivo (resolución, calidad, brillo, contraste, color, exposición).

Se aplican en el SENSOR del ESP32 (firmware CameraWebServer, ruta /control), así mejora la
imagen real que llega al sistema y no solo cómo se ve en pantalla. Se guardan en
data/ajustes_camara.json para conservarlos entre sesiones y se vuelven a enviar cada vez que
el dispositivo se (re)conecta, porque si el ESP32 se reinicia pierde sus ajustes.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, fields

from . import config

log = logging.getLogger("cerebro.ajustes")

ARCHIVO = config.DATA_DIR / "ajustes_camara.json"

# Valores de framesize del controlador de cámara del ESP32 (esp32-camera)
RESOLUCIONES = {"QVGA": 5, "CIF": 6, "HVGA": 7, "VGA": 8, "SVGA": 9}
# Calidad JPEG del sensor: número MENOR = mejor imagen (y archivo más pesado)
CALIDADES = {"alta": 10, "media": 14, "baja": 20}


@dataclass
class Ajustes:
    resolucion: str = "VGA"          # QVGA · CIF · HVGA · VGA · SVGA
    calidad: str = "alta"            # alta · media · baja
    brillo: int = 1                  # -2 … 2
    contraste: int = 1               # -2 … 2
    saturacion: int = 0              # -2 … 2
    exposicion_nocturna: bool = True  # AEC DSP del sensor: mejora escenas oscuras
    correccion_pixeles: bool = True  # corrige píxeles negros/blancos defectuosos (BPC/WPC)
    realce_ia: bool = True           # segunda pasada con contraste realzado si la imagen es oscura

    def validar(self) -> "Ajustes":
        self.resolucion = self.resolucion.upper() if self.resolucion.upper() in RESOLUCIONES else "VGA"
        self.calidad = self.calidad if self.calidad in CALIDADES else "alta"
        for campo in ("brillo", "contraste", "saturacion"):
            setattr(self, campo, max(-2, min(2, int(getattr(self, campo)))))
        return self

    def parametros_esp32(self) -> list[tuple[str, int]]:
        """Pares (variable, valor) para GET /control?var=…&val=… del CameraWebServer."""
        return [
            ("framesize", RESOLUCIONES[self.resolucion]),
            ("quality", CALIDADES[self.calidad]),
            ("brightness", self.brillo),
            ("contrast", self.contraste),
            ("saturation", self.saturacion),
            ("aec2", int(self.exposicion_nocturna)),
            ("bpc", int(self.correccion_pixeles)),
            ("wpc", int(self.correccion_pixeles)),
            ("lenc", 1),     # corrección de sombreado del lente (bordes oscuros)
        ]


def _por_defecto() -> Ajustes:
    a = Ajustes()
    # compatibilidad con el .env del paso 2 (ESP32_RESOLUCION)
    if config.ESP32_RESOLUCION in RESOLUCIONES:
        a.resolucion = config.ESP32_RESOLUCION
    return a


def cargar() -> Ajustes:
    try:
        datos = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        nombres = {f.name for f in fields(Ajustes)}
        return Ajustes(**{k: v for k, v in datos.items() if k in nombres}).validar()
    except FileNotFoundError:
        return _por_defecto()
    except Exception as e:
        log.warning("No se pudieron leer los ajustes de cámara (%s); se usan los de fábrica", e)
        return _por_defecto()


def guardar(a: Ajustes) -> None:
    ARCHIVO.write_text(json.dumps(asdict(a), ensure_ascii=False, indent=2), encoding="utf-8")


ajustes = cargar()


def actualizar(cambios: dict) -> Ajustes:
    global ajustes
    nombres = {f.name for f in fields(Ajustes)}
    datos = asdict(ajustes) | {k: v for k, v in cambios.items() if k in nombres}
    ajustes = Ajustes(**datos).validar()
    guardar(ajustes)
    return ajustes


def restablecer() -> Ajustes:
    global ajustes
    ajustes = _por_defecto()
    guardar(ajustes)
    return ajustes
