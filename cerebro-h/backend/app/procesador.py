"""Ciclo de detección (CDU-02, paso 2): toma la imagen más reciente de la cámara, detecta
personas y objetos, mide el tiempo de respuesta y registra en el historial.

Corre en paralelo a la captura: la imagen nueva llega por `camara` y este ciclo la analiza
en un hilo aparte para no bloquear el servidor (el modelo usa la CPU).
"""
from __future__ import annotations

import asyncio
import io
import logging
import math
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageOps, ImageStat

from . import ajustes_camara, config, database
from .camara import camara
from .memoria import Coincidencia, memoria

if TYPE_CHECKING:   # el modelo (numpy, onnxruntime) se importa al cargarlo, no al arrancar
    from .detector import Detector, Objeto

log = logging.getLogger("cerebro.procesador")
PASO_MAX_RELOJ = 2.0   # segundos que, como mucho, suma cada análisis al reloj de registro
RECONOCER_MAXIMO = 4   # elementos por imagen que se comparan con la memoria (los más confiables)


def luminancia(imagen: Image.Image) -> float:
    """Brillo medio de la imagen (0 = negro, 255 = blanco), calculado sobre una miniatura."""
    return ImageStat.Stat(imagen.convert("L").resize((80, 60))).mean[0]


def realzar_imagen(imagen: Image.Image) -> Image.Image:
    """Mejora una imagen oscura para la IA: estira el contraste y aclara los tonos medios
    (corrección gamma) para llevar el brillo medio a cerca del 45 %."""
    salida = ImageOps.autocontrast(imagen.convert("RGB"), cutoff=1)
    lum = max(1.0, luminancia(salida))
    if lum < 110:
        gamma = max(0.4, min(1.0, math.log(0.45) / math.log(lum / 255)))
        tabla = [min(255, int((i / 255) ** gamma * 255 + 0.5)) for i in range(256)] * 3
        salida = salida.point(tabla)
    return salida


def _calidad(objetos: list["Objeto"]) -> tuple:
    """Para comparar dos resultados: primero lo que no es incierto, luego la confianza."""
    claros = [o.confianza for o in objetos if not o.incierto]
    return (len(claros), max(claros, default=0), max((o.confianza for o in objetos), default=0))


def recortar(imagen: Image.Image, caja_normalizada) -> Image.Image:
    """Recorte del elemento, ampliado un 10 % para conservar algo de contexto."""
    x1, y1, x2, y2 = caja_normalizada
    margen_x, margen_y = (x2 - x1) * 0.10, (y2 - y1) * 0.10
    caja = (
        max(0, int((x1 - margen_x) * imagen.width)), max(0, int((y1 - margen_y) * imagen.height)),
        min(imagen.width, max(1, int((x2 + margen_x) * imagen.width))),
        min(imagen.height, max(1, int((y2 + margen_y) * imagen.height))),
    )
    return imagen.crop(caja).convert("RGB")


def guardar_recorte(imagen: Image.Image, objeto: "Objeto", cuando: datetime) -> str:
    """Guarda el recorte del elemento en la carpeta privada (RNF-05) y devuelve su ruta
    relativa a data/imagenes."""
    carpeta = config.RECORTES_DIR / cuando.strftime("%Y-%m-%d")
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = f"{cuando.strftime('%H%M%S_%f')}_{objeto.etiqueta.replace(' ', '-')}.jpg"
    recortar(imagen, objeto.caja).save(carpeta / nombre, "JPEG", quality=88)
    return (carpeta / nombre).relative_to(config.IMAGENES_DIR).as_posix()


def registrar(objeto: "Objeto", ruta_recorte: str | None, cuando: datetime) -> int:
    """Inserta la detección en la tabla `detecciones` (RF-11).

    - reconocido: la memoria lo identificó (se guarda con su nombre específico y la semejanza);
    - requiere_ensenanza: detección clara que la memoria no conoce (o solo «se parece»);
    - incierto: confianza baja (P02-B).
    """
    m = objeto.memoria if objeto.memoria and objeto.memoria.get("nivel") == "reconocido" else None
    if objeto.incierto:
        resultado, etiqueta, elemento, sem = "incierto", objeto.etiqueta, None, None
    elif m:
        resultado, etiqueta, elemento, sem = "reconocido", m["nombre"], m["elemento_id"], m["semejanza"]
    else:
        resultado, etiqueta, elemento, sem = "requiere_ensenanza", objeto.etiqueta, None, None
    with database.sesion() as con:
        cur = con.execute(
            "INSERT INTO detecciones (etiqueta, categoria, resultado, confianza, imagen_ruta, elemento_id, "
            "semejanza, fecha_hora) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (etiqueta, objeto.categoria, resultado, round(objeto.confianza, 4),
             ruta_recorte, elemento, sem, cuando.strftime("%Y-%m-%d %H:%M:%S")),
        )
        return int(cur.lastrowid)


def _iou(a, b) -> float:
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


@dataclass
class Procesador:
    estado_modelo: str = "apagado"        # apagado | cargando | listo | no_disponible
    error: str | None = None
    detector: "Detector | None" = None
    nombre_modelo: str | None = None
    # último resultado
    seq: int = -1
    frame: bytes | None = None
    frame_hora: datetime | None = None
    objetos: list = field(default_factory=list)
    realce_usado: bool = False                             # se usó la segunda pasada con realce
    registrados: list[int] = field(default_factory=list)   # ids registrados con esta imagen
    tiempo_modelo_ms: float | None = None                  # solo el modelo
    tiempo_respuesta_ms: float | None = None               # desde que llegó la imagen (RNF-01)
    historial_tiempos: deque = field(default_factory=lambda: deque(maxlen=30))
    total_registradas: int = 0
    _ultimo_visto: dict = field(default_factory=dict)      # clase -> instante en que se vio
    _clases_previas: set = field(default_factory=set)      # tipos vistos en la imagen anterior
    _reloj: float = 0.0                                    # tiempo de observación acumulado
    _ultimo_analisis: float | None = None
    # Memoria por semejanza (paso 3)
    motor: "MotorHuellas | None" = None
    estado_memoria: str = "apagado"                        # apagado | cargando | listo | no_disponible
    nombre_memoria: str = ""
    _cache_reconocer: dict = field(default_factory=dict)   # (clase, orden) -> último resultado
    _recientes: deque = field(default_factory=lambda: deque(maxlen=10))   # (seq, jpeg, objetos)
    _reservas: dict = field(default_factory=dict)           # token -> elemento apartado para enseñar
    _tarea: asyncio.Task | None = None

    # -------------------------------------------------------------- resumen
    def resumen(self) -> dict:
        tiempos = list(self.historial_tiempos)
        return {
            "activa": config.DETECCION_ACTIVA,
            "modelo": self.estado_modelo,
            "nombre_modelo": self.nombre_modelo,
            "error": self.error,
            "seq": self.seq,
            "fecha_hora": self.frame_hora.isoformat(timespec="seconds") if self.frame_hora else None,
            "objetos": [o.como_dict() for o in self.objetos],
            "registrados": self.registrados,
            "realce_usado": self.realce_usado,
            "tiempo_modelo_ms": round(self.tiempo_modelo_ms) if self.tiempo_modelo_ms is not None else None,
            "tiempo_respuesta_ms": round(self.tiempo_respuesta_ms) if self.tiempo_respuesta_ms is not None else None,
            "tiempo_promedio_ms": round(sum(tiempos) / len(tiempos)) if tiempos else None,
            "umbrales": {"minima": config.CONFIANZA_MINIMA, "media": config.CONFIANZA_MEDIA,
                         "alta": config.CONFIANZA_ALTA},
            "memoria": {"estado": self.estado_memoria, "nombre_modelo": self.nombre_memoria,
                        "elementos": memoria.total},
        }

    # -------------------------------------------------------------- análisis
    def analizar(self, datos: bytes, seq: int, recibida_ts: float, recibida_hora: datetime) -> None:
        """Se ejecuta en un hilo aparte (usa la CPU)."""
        imagen = Image.open(io.BytesIO(datos))
        imagen.load()
        inicio = time.perf_counter()
        objetos = self.detector.detectar(imagen)
        realce = False
        # Imagen oscura y resultado pobre: segunda pasada con contraste realzado (se queda
        # con el mejor de los dos resultados, así nunca empeora).
        if (ajustes_camara.ajustes.realce_ia and (not objetos or all(o.incierto for o in objetos))
                and luminancia(imagen) < config.REALCE_LUMINANCIA):
            realzada = realzar_imagen(imagen)
            otros = self.detector.detectar(realzada)
            if _calidad(otros) > _calidad(objetos):
                objetos, imagen, realce = otros, realzada, True
        huellas = self._reconocer(imagen, objetos)
        self.tiempo_modelo_ms = (time.perf_counter() - inicio) * 1000
        self.realce_usado = realce

        registrados = []
        for objeto in self._por_registrar(objetos, self._avanzar_reloj(time.monotonic())):
            try:
                ruta = guardar_recorte(imagen, objeto, recibida_hora)
                registrados.append(registrar(objeto, ruta, recibida_hora))
                h = huellas.get(id(objeto))
                if objeto.memoria and h is not None:
                    memoria.aprender_de_deteccion(Coincidencia(**objeto.memoria), h, recibida_hora)
            except Exception:
                log.exception("No se pudo registrar la detección de %s", objeto.etiqueta)
        self.total_registradas += len(registrados)
        self._recientes.append((seq, datos, objetos))

        self.seq, self.frame, self.frame_hora = seq, datos, recibida_hora
        self.objetos, self.registrados = objetos, registrados
        self.tiempo_respuesta_ms = (time.monotonic() - recibida_ts) * 1000
        self.historial_tiempos.append(self.tiempo_respuesta_ms)

    # -------------------------------------------------------------- memoria (paso 3)
    def _reconocer(self, imagen: Image.Image, objetos: list["Objeto"]) -> dict:
        """Compara los elementos claros de la imagen con la memoria (RF-09) y deja el
        resultado en `objeto.memoria`. Devuelve las huellas calculadas (id(objeto) -> Huellas).

        Para no recargar la CPU, la huella de un mismo elemento que sigue en su sitio se
        reutiliza durante RECONOCER_INTERVALO segundos."""
        calculadas: dict = {}
        if self.motor is None or memoria.total == 0:
            return calculadas
        ahora = time.monotonic()
        claros = sorted((o for o in objetos if not o.incierto), key=lambda o: -o.confianza)[:RECONOCER_MAXIMO]
        orden_clase: dict = {}
        for o in claros:
            clave = (o.clase, orden_clase.get(o.clase, 0))
            orden_clase[o.clase] = clave[1] + 1
            previo = self._cache_reconocer.get(clave)
            if (previo and ahora - previo["t"] < config.RECONOCER_INTERVALO
                    and previo["version"] == memoria.version and _iou(previo["caja"], o.caja) > 0.3):
                coincidencia, h = previo["coincidencia"], previo["huellas"]
            else:
                try:
                    h = self.motor.calcular(recortar(imagen, o.caja), o.categoria)
                    coincidencia = memoria.comparar(h, o.categoria)
                except Exception:
                    log.exception("No se pudo comparar con la memoria")
                    continue
                self._cache_reconocer[clave] = {"t": ahora, "coincidencia": coincidencia, "huellas": h,
                                                "version": memoria.version, "caja": o.caja}
            o.memoria = coincidencia.como_dict() if coincidencia else None
            calculadas[id(o)] = h
        return calculadas

    def elemento_para_ensenar(self, seq: int, indice: int) -> tuple[Image.Image, "Objeto", "Huellas"]:
        """Recorte, objeto y huellas de un elemento de una imagen analizada hace poco."""
        if self.motor is None:
            raise RuntimeError("La memoria todavía no está lista. Espere unos segundos.")
        for s, datos, objetos in reversed(self._recientes):
            if s == seq:
                break
        else:
            raise LookupError("Esa imagen ya no está disponible. Vuelva a intentarlo.")
        if not 0 <= indice < len(objetos):
            raise LookupError("El elemento ya no está en la imagen.")
        objeto = objetos[indice]
        if objeto.incierto:
            raise ValueError("Solo se puede enseñar una detección clara (confianza media o alta).")
        imagen = Image.open(io.BytesIO(datos)).convert("RGB")
        recorte = recortar(imagen, objeto.caja)
        return recorte, objeto, self.motor.calcular(recorte, objeto.categoria)

    def reservar(self, seq: int, indice: int) -> str:
        """Aparta el elemento mientras el operador escribe el nombre (la imagen en vivo sigue
        cambiando). Se guardan como máximo 5 reservas durante 15 minutos."""
        recorte, objeto, huellas = self.elemento_para_ensenar(seq, indice)
        ahora = time.monotonic()
        self._reservas = {t: r for t, r in self._reservas.items() if ahora - r["t"] < 900}
        while len(self._reservas) >= 5:
            self._reservas.pop(next(iter(self._reservas)))
        token = uuid.uuid4().hex
        self._reservas[token] = {"t": ahora, "recorte": recorte, "objeto": objeto, "huellas": huellas}
        return token

    def reserva(self, token: str) -> dict | None:
        return self._reservas.get(token)

    def soltar_reserva(self, token: str) -> None:
        self._reservas.pop(token, None)

    def olvidar_cache(self) -> None:
        self._cache_reconocer.clear()

    def _avanzar_reloj(self, real: float) -> float:
        """Reloj que solo avanza mientras se analizan imágenes.

        Cada análisis suma como máximo PASO_MAX_RELOJ segundos: durante un corte de conexión
        (o con el video muy lento) el reloj casi no avanza, así que al volver la imagen no
        se registran otra vez los elementos que seguían a la vista.
        """
        if self._ultimo_analisis is not None:
            self._reloj += min(max(real - self._ultimo_analisis, 0.0), PASO_MAX_RELOJ)
        self._ultimo_analisis = real
        return self._reloj

    def _por_registrar(self, objetos: list["Objeto"], ahora: float) -> list["Objeto"]:
        """Un registro por tipo de elemento cada vez que APARECE (no en cada imagen).

        Si el elemento sigue a la vista no se repite; se registra de nuevo solo después de
        no verlo durante REGISTRO_PAUSA_SEG. Por cada tipo se guarda el de mayor confianza.
        Un resultado incierto se registra solo si el mismo tipo también salió en la imagen
        anterior: así no se llena el historial con lecturas sueltas de una sola imagen.
        """
        mejores: dict = {}
        def orden(o):   # se prefiere lo reconocido por la memoria y luego la confianza
            return (bool(o.memoria and o.memoria.get("nivel") == "reconocido"), o.confianza)
        for o in objetos:
            if o.clase not in mejores or orden(o) > orden(mejores[o.clase]):
                mejores[o.clase] = o
        previas, self._clases_previas = self._clases_previas, set(mejores)
        nuevos = []
        for clase, objeto in mejores.items():
            if objeto.incierto and clase not in previas:
                continue        # aún sin confirmar: se decide con la siguiente imagen
            visto = self._ultimo_visto.get(clase)
            if visto is None or ahora - visto > config.REGISTRO_PAUSA_SEG:
                nuevos.append(objeto)
            self._ultimo_visto[clase] = ahora
        return nuevos

    # -------------------------------------------------------------- ciclo
    async def _cargar(self) -> None:
        self.estado_modelo = "cargando"
        try:
            from .detector import crear_detector
            self.detector = await asyncio.to_thread(crear_detector)
            self.nombre_modelo = self.detector.nombre
            self.estado_modelo = "listo"
            log.info("Detector listo: %s", self.nombre_modelo)
        except Exception as e:
            self.estado_modelo, self.error = "no_disponible", str(e)
            log.error("La detección no está disponible: %s", e)
            return
        await self._cargar_memoria()

    async def _cargar_memoria(self) -> None:
        if not config.MEMORIA_ACTIVA:
            self.estado_memoria = "apagado"
            return
        self.estado_memoria = "cargando"
        try:
            from .semejanza import crear_motor
            self.motor = await asyncio.to_thread(crear_motor)
            await asyncio.to_thread(memoria.recargar)
            self.nombre_memoria = self.motor.nombre
            self.estado_memoria = "listo"
            log.info("Memoria lista: %s · %d elementos aprendidos", self.nombre_memoria, memoria.total)
        except Exception as e:
            self.estado_memoria = "no_disponible"
            log.error("La memoria por semejanza no está disponible: %s", e)

    async def _bucle(self) -> None:
        await self._cargar()
        if self.estado_modelo != "listo":
            return
        while True:
            inicio = time.monotonic()
            try:
                if (camara.estado() == "conectado" and camara.ultimo_frame is not None
                        and camara.frame_seq != self.seq):
                    await asyncio.to_thread(
                        self.analizar, camara.ultimo_frame, camara.frame_seq,
                        camara.ultimo_frame_ts, camara.ultimo_frame_hora,
                    )
            except Exception:   # el ciclo nunca debe morir
                log.exception("Error en el ciclo de detección")
            await asyncio.sleep(max(0.05, config.DETECCION_INTERVALO - (time.monotonic() - inicio)))

    def iniciar(self) -> None:
        if config.DETECCION_ACTIVA and self._tarea is None:
            self._tarea = asyncio.create_task(self._bucle())

    async def detener(self) -> None:
        if self._tarea:
            self._tarea.cancel()
            try:
                await self._tarea
            except asyncio.CancelledError:
                pass
            self._tarea = None


procesador = Procesador()


def ruta_recorte_segura(relativa: str) -> Path | None:
    """Convierte la ruta guardada en la base de datos en una ruta dentro de la carpeta
    privada, rechazando cualquier intento de salir de ella."""
    if not relativa:
        return None
    base = config.IMAGENES_DIR.resolve()
    ruta = (base / relativa).resolve()
    if base not in ruta.parents or not ruta.is_file():
        return None
    return ruta
