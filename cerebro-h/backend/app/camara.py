"""Gestión de la conexión con el ESP32-S3-CAM (RF-01, RF-02, RF-03; CDU-01 y CDU-06).

Mantiene la última imagen válida, la hora del último contacto y calcula el estado
de la conexión que ve el operador:

    buscando      -> todavía no ha llegado ninguna imagen (P01-A)
    modo_ap       -> el dispositivo está en modo punto de acceso (P01-B)
    conectado     -> llegan imágenes (P01-C, P02...)
    sin_conexion  -> llegaban imágenes y dejaron de llegar (P07-A)
    reconectando  -> el operador pidió reintentar y se está intentando (P07-B)

Además registra dos avisos temporales: "reconexion" (P07-C) e "imagen_danada" (P07-D).
"""
import asyncio
import io
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

import httpx
from PIL import Image

from . import ajustes_camara, config
from .simulador import Simulador

log = logging.getLogger("cerebro.camara")

ESTADOS = ("buscando", "modo_ap", "conectado", "sin_conexion", "reconectando")
VENTANA_RECONEXION = 10.0   # segundos que dura un intento manual de reconexión
MAX_INTENTOS_VISIBLES = 3


def validar_imagen_ligera(datos: bytes) -> bool:
    """Revisión rápida para el video (hasta 12 imágenes por segundo): marcas de inicio y fin
    del JPEG y encabezado legible. La decodificación completa la hace la detección."""
    if not datos or len(datos) < 100 or datos[:2] != b"\xff\xd8" or datos[-2:] != b"\xff\xd9":
        return False
    try:
        with Image.open(io.BytesIO(datos)) as img:
            return img.width >= 16 and img.height >= 16
    except Exception:
        return False


def extraer_jpegs(buffer: bytearray) -> list[bytes]:
    """Saca del flujo MJPEG las imágenes completas (de FFD8 a FFD9) y deja el resto en el buffer."""
    imagenes = []
    while True:
        inicio = buffer.find(b"\xff\xd8")
        if inicio < 0:
            buffer.clear()
            break
        fin = buffer.find(b"\xff\xd9", inicio + 2)
        if fin < 0:
            del buffer[:inicio]
            if len(buffer) > 3_000_000:      # algo salió mal: no acumular memoria
                buffer.clear()
            break
        imagenes.append(bytes(buffer[inicio:fin + 2]))
        del buffer[:fin + 2]
    return imagenes


def url_video() -> str:
    """Video del CameraWebServer: mismo equipo, puerto 81, ruta /stream."""
    if config.ESP32_URL_VIDEO:
        return config.ESP32_URL_VIDEO
    partes = urlsplit(config.ESP32_URL)
    return f"{partes.scheme or 'http'}://{partes.hostname}:81/stream"


async def aplicar_ajustes(cliente: httpx.AsyncClient, ajustes: "ajustes_camara.Ajustes") -> int:
    """Envía al ESP32 solo los ajustes que tiene distintos (GET /control?var=…&val=…).

    Primero lee /status (los valores actuales del CameraWebServer) para no repetir lo que ya
    está aplicado: así, al reconectarse, normalmente basta con una sola petición. Cada cambio
    se reintenta una vez si el ESP32 tarda en responder (está ocupado enviando el video).
    Devuelve cuántos ajustes quedaron aplicados.
    """
    deseados = ajustes.parametros_esp32()
    actuales: dict = {}
    try:
        r = await cliente.get(f"{config.ESP32_URL}/status", timeout=4.0)
        if r.status_code == 200:
            actuales = r.json()
    except Exception:
        pass                                   # firmware sin /status: se envían todos
    pendientes = [(v, x) for v, x in deseados if actuales.get(v) != x]
    if not pendientes:
        log.info("Ajustes de imagen: el dispositivo ya los tenía aplicados (%s, calidad %s)",
                 ajustes.resolucion, ajustes.calidad)
        return len(deseados)
    aceptados = 0
    for variable, valor in pendientes:
        for _ in range(2):
            try:
                r = await cliente.get(f"{config.ESP32_URL}/control",
                                      params={"var": variable, "val": valor}, timeout=4.0)
                aceptados += r.status_code == 200
                break
            except Exception:
                await asyncio.sleep(0.5)       # ocupado: un reintento
        # cambiar la resolución reinicia el sensor: darle un momento antes del siguiente ajuste
        await asyncio.sleep(0.8 if variable == "framesize" else 0.15)
    log.info("Ajustes de imagen enviados al dispositivo: %d de %d cambios aceptados "
             "(%d ya estaban; %s, calidad %s)", aceptados, len(pendientes),
             len(deseados) - len(pendientes), ajustes.resolucion, ajustes.calidad)
    return aceptados + len(deseados) - len(pendientes)


def validar_imagen(datos: bytes) -> bool:
    """True si los bytes son una imagen completa y decodificable (descarta cuadros dañados)."""
    if not datos or len(datos) < 100:
        return False
    try:
        with Image.open(io.BytesIO(datos)) as img:
            img.load()  # fuerza la decodificación completa: falla si está truncada
            return img.width >= 16 and img.height >= 16
    except Exception:
        return False


@dataclass
class Camara:
    modo: str = config.MODO_CAMARA
    ultimo_frame: bytes | None = None
    ultimo_frame_hora: datetime | None = None
    ultimo_frame_ts: float = 0.0                 # instante (monotónico) en que llegó la imagen
    fuente: str = "foto"                         # foto | video: cómo están llegando las imágenes
    fps: float = 0.0                             # imágenes por segundo recibidas (promedio)
    _video_pausa_hasta: float = 0.0              # si el video falla, se usa «foto» un tiempo
    _ultimo_aceptado: float = 0.0
    frame_seq: int = 0
    ultimo_contacto_ts: float | None = None      # cualquier respuesta del dispositivo
    alguna_vez_conectado: bool = False
    modo_ap_detectado: bool = False
    reconectando_hasta: float = 0.0
    intento_reconexion: int = 0
    aviso_tipo: str | None = None
    aviso_ts: float = 0.0
    imagenes_danadas: int = 0
    simulador: Simulador = field(default_factory=Simulador)
    _tarea: asyncio.Task | None = None
    _estado_anterior: str = "buscando"
    _resolucion_pendiente: bool = True           # enviar los ajustes de imagen al (re)conectar
    _tarea_ajustes: asyncio.Task | None = None

    # ------------------------------------------------------------------ estado
    def estado(self) -> str:
        ahora = time.monotonic()
        if self.ultimo_contacto_ts and ahora - self.ultimo_contacto_ts <= config.TIMEOUT_CONEXION:
            return "conectado"
        if self.modo_ap_detectado:
            return "modo_ap"
        if not self.alguna_vez_conectado:
            return "buscando"
        if ahora < self.reconectando_hasta:
            return "reconectando"
        return "sin_conexion"

    def aviso_vigente(self) -> dict | None:
        if not self.aviso_tipo:
            return None
        duracion = (config.AVISO_RECONEXION_SEG if self.aviso_tipo == "reconexion"
                    else config.AVISO_IMAGEN_DANADA_SEG)
        if time.monotonic() - self.aviso_ts > duracion:
            self.aviso_tipo = None
            return None
        return {"tipo": self.aviso_tipo}

    def descartar_aviso(self) -> None:
        self.aviso_tipo = None

    def resumen(self) -> dict:
        est = self.estado()
        seg = None
        if self.ultimo_contacto_ts:
            seg = round(time.monotonic() - self.ultimo_contacto_ts, 1)
        return {
            "estado": est,
            "modo_camara": self.modo,
            "fuente": self.fuente,
            "fps": round(self.fps, 1) if self.estado() == "conectado" else 0,
            "modo_configurado": config.MODO_CAMARA,   # el del .env (para «volver al dispositivo»)
            "segundos_desde_contacto": seg,
            "ultimo_contacto": self.ultimo_frame_hora.isoformat(timespec="seconds") if self.ultimo_frame_hora else None,
            "direccion": self.simulador.direccion if self.modo == "simulador" else config.ESP32_URL,
            "red": "Red propia del dispositivo (AP)" if est == "modo_ap" else "Red local del laboratorio",
            "intento_reconexion": min(self.intento_reconexion, MAX_INTENTOS_VISIBLES) if est == "reconectando" else 0,
            "aviso": self.aviso_vigente(),
            "imagen": {
                "disponible": self.ultimo_frame is not None,
                "seq": self.frame_seq,
                "fecha_hora": self.ultimo_frame_hora.isoformat(timespec="seconds") if self.ultimo_frame_hora else None,
            },
            "imagenes_danadas": self.imagenes_danadas,
        }

    # -------------------------------------------------------------- recepción
    def recibir_imagen(self, datos: bytes, ligera: bool = False) -> bool:
        """Punto único de entrada de imágenes (simulador, pull o push del ESP32)."""
        estado_previo = self.estado()
        self.ultimo_contacto_ts = time.monotonic()   # el dispositivo respondió
        self.modo_ap_detectado = False
        if not (validar_imagen_ligera(datos) if ligera else validar_imagen(datos)):
            self.imagenes_danadas += 1
            self.aviso_tipo, self.aviso_ts = "imagen_danada", time.monotonic()
            log.warning("Imagen dañada o incompleta descartada (%s bytes)", len(datos or b""))
            return False
        if estado_previo in ("sin_conexion", "reconectando"):
            self.aviso_tipo, self.aviso_ts = "reconexion", time.monotonic()
            log.info("Conexión restablecida con el dispositivo")
        self.alguna_vez_conectado = True
        self.reconectando_hasta = 0.0
        self.intento_reconexion = 0
        self.ultimo_frame = datos
        self.ultimo_frame_hora = datetime.now()
        ahora = time.monotonic()
        if self.ultimo_frame_ts:
            intervalo = max(1e-3, ahora - self.ultimo_frame_ts)
            self.fps = 0.8 * self.fps + 0.2 * (1 / intervalo) if self.fps else 1 / intervalo
        self.ultimo_frame_ts = ahora
        self.frame_seq += 1
        return True

    def cambiar_modo(self, modo: str) -> None:
        """Cambia entre la cámara real y el simulador sin reiniciar el servidor.

        Lo usa la pantalla de conexión («Usar el simulador» / «Volver a buscar el dispositivo»).
        """
        if modo not in ("simulador", "esp32"):
            raise ValueError("Modo no válido")
        if modo == self.modo:
            return
        self.modo = modo
        self.ultimo_contacto_ts = None
        self.alguna_vez_conectado = False
        self.modo_ap_detectado = False
        self.reconectando_hasta = 0.0
        self.intento_reconexion = 0
        self.aviso_tipo = None
        self._resolucion_pendiente = True
        self._video_pausa_hasta = 0.0
        self.fuente, self.fps = "foto", 0.0
        if modo == "simulador":
            self.simulador.fijar_escenario("normal")   # sin la demora inicial
        log.info("Modo de cámara cambiado a '%s'", modo)

    def solicitar_reconexion(self) -> None:
        """Botón «Reintentar conexión» (P07-A -> P07-B)."""
        if self.estado() in ("sin_conexion", "reconectando"):
            self.reconectando_hasta = time.monotonic() + VENTANA_RECONEXION
            self.intento_reconexion = max(self.intento_reconexion, 0) + 1
            self._video_pausa_hasta = 0.0          # volver a intentar el video de inmediato

    # ------------------------------------------------------------------ bucle
    async def _ciclo_simulador(self) -> None:
        datos = self.simulador.siguiente()
        if datos is not None:
            self.recibir_imagen(datos)
        elif self.simulador.escenario == "modo_ap":
            self.modo_ap_detectado = True
        elif self.estado() == "reconectando":
            self.intento_reconexion += 1

    async def _leer_video(self, cliente: httpx.AsyncClient) -> bool:
        """Lee el video continuo (MJPEG) del ESP32 hasta que se corte. Devuelve True si llegó
        al menos una imagen (el dispositivo sí tiene video), False si no se pudo abrir."""
        buffer = bytearray()
        recibio = False
        minimo = 1 / max(0.5, config.VIDEO_FPS_MAX)
        tiempo = httpx.Timeout(config.TIMEOUT_PETICION, read=config.TIMEOUT_CONEXION)
        async with cliente.stream("GET", url_video(), timeout=tiempo) as r:
            r.raise_for_status()
            async for trozo in r.aiter_bytes():
                if self.modo != "esp32":
                    break
                buffer.extend(trozo)
                for jpeg in extraer_jpegs(buffer):
                    ahora = time.monotonic()
                    if ahora - self._ultimo_aceptado < minimo:
                        continue                         # limitar imágenes por segundo
                    self._ultimo_aceptado = ahora
                    if self.recibir_imagen(jpeg, ligera=True):
                        if not recibio:
                            recibio = True
                            self.fuente = "video"
                            log.info("Recibiendo video del dispositivo (%s)", url_video())
                        if self._resolucion_pendiente:
                            self._pedir_resolucion(cliente)
                self._registrar_estado()
        return recibio

    async def _ciclo_esp32(self, cliente: httpx.AsyncClient) -> None:
        if config.CAPTURA_MODO == "video" and time.monotonic() >= self._video_pausa_hasta:
            try:
                if await self._leer_video(cliente):
                    return                               # el video se cortó: se reintenta
            except Exception as e:
                log.debug("Video no disponible: %s", e)
            self._video_pausa_hasta = time.monotonic() + 3   # reintentar el video en 3 s
        self.fuente = "foto"
        try:
            r = await cliente.get(config.ESP32_URL + config.ESP32_RUTA_CAPTURA)
            r.raise_for_status()
            self.recibir_imagen(r.content)
            if config.CAPTURA_MODO == "video" and self._video_pausa_hasta:
                # la foto funciona pero el video no: este firmware no tiene video
                self._video_pausa_hasta = time.monotonic() + 60
            if self._resolucion_pendiente:
                self._pedir_resolucion(cliente)
            return
        except Exception as e:  # sin respuesta del dispositivo en la red del laboratorio
            log.debug("ESP32 no responde: %s", e)
        if self.estado() == "reconectando":
            self.intento_reconexion += 1
        # ¿El PC está conectado a la red propia del dispositivo (modo AP)?
        # Solo se acepta si el firmware de Cerebro H+ lo confirma en /estado.
        try:
            r = await cliente.get(config.ESP32_AP_URL + "/estado", timeout=1.0)
            self.modo_ap_detectado = r.status_code == 200 and r.json().get("modo") == "punto_de_acceso"
        except Exception:
            self.modo_ap_detectado = False

    def _pedir_resolucion(self, cliente: httpx.AsyncClient) -> None:
        """Envía al ESP32 los ajustes de imagen guardados (resolución, calidad, brillo,
        contraste, color y exposición) EN SEGUNDO PLANO, para que el video no se detenga
        mientras el dispositivo responde.

        Se repite después de cada desconexión, porque si el ESP32 se reinicia vuelve a sus
        valores de fábrica. Con otro firmware las peticiones simplemente no tienen efecto.
        """
        self._resolucion_pendiente = False
        if self._tarea_ajustes and not self._tarea_ajustes.done():
            return
        self._tarea_ajustes = asyncio.create_task(self._enviar_ajustes(cliente))

    async def _enviar_ajustes(self, cliente: httpx.AsyncClient) -> None:
        try:
            await aplicar_ajustes(cliente, ajustes_camara.ajustes)
        except Exception as e:                 # p. ej., el servidor se está cerrando
            log.info("No se pudieron enviar los ajustes de imagen: %s", e)

    def _registrar_estado(self) -> None:
        est = self.estado()
        if est != self._estado_anterior:
            log.info("Estado de conexión: %s -> %s", self._estado_anterior, est)
            self._estado_anterior = est
            if est != "conectado":
                self._resolucion_pendiente = True

    async def _bucle(self) -> None:
        log.info("Cámara iniciada en modo '%s'", self.modo)
        # trust_env=False: el ESP32 está en la red local, nunca se usa un proxy
        async with httpx.AsyncClient(timeout=config.TIMEOUT_PETICION, trust_env=False) as cliente:
            while True:
                inicio = time.monotonic()
                try:
                    if self.modo == "simulador":
                        await self._ciclo_simulador()
                    elif self.modo == "esp32":
                        await self._ciclo_esp32(cliente)
                    # en otro modo solo se reciben imágenes por POST /api/esp32/imagen
                except Exception:  # el bucle nunca debe morir
                    log.exception("Error en el ciclo de captura")
                self._registrar_estado()
                await asyncio.sleep(max(0.05, config.INTERVALO_CAPTURA - (time.monotonic() - inicio)))

    def iniciar(self) -> None:
        if self._tarea is None:
            self._tarea = asyncio.create_task(self._bucle())

    async def detener(self) -> None:
        if self._tarea:
            self._tarea.cancel()
            try:
                await self._tarea
            except asyncio.CancelledError:
                pass
            self._tarea = None


camara = Camara()
