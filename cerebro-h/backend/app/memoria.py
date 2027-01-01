"""Memoria por semejanza (paso 3 · RF-08, RF-09, RF-10, RF-12).

Cada elemento aprendido (persona u objeto) tiene un nombre, una descripción, una foto de
referencia y varias huellas (de apariencia y, si es persona, de rostro). Una detección nueva
se compara con todas las huellas y se queda con el elemento más parecido:

- semejanza ≥ RECONOCER  -> «reconocido»: se muestra su nombre (RF-10).
- MINIMA ≤ semejanza < RECONOCER -> «parecido»: «¿Es X?»; el operador confirma o enseña.
- semejanza < MINIMA -> nuevo: requiere enseñanza (RF-12).

Para personas manda el rostro cuando se ve una cara: si la cara no coincide, la ropa
parecida no basta para reconocer a alguien.
"""
from __future__ import annotations

import shutil
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

from . import config, database
from .semejanza import Huellas, a_bytes, de_bytes

PARECIDO_MAXIMO_PARA_AGREGAR = 0.95   # una vista casi idéntica no aporta: no se guarda


@dataclass
class Coincidencia:
    elemento_id: int
    nombre: str
    semejanza: float
    por: str        # "rostro" | "apariencia"
    nivel: str      # "reconocido" | "parecido"

    def como_dict(self) -> dict:
        d = asdict(self)
        d["semejanza"] = round(self.semejanza, 3)
        return d


def umbrales(categoria: str, por: str) -> tuple[float, float]:
    """(reconocer, mínima) según lo que se compara."""
    if por == "rostro":
        return config.SEMEJANZA_ROSTRO_RECONOCER, config.SEMEJANZA_ROSTRO_MINIMA
    if categoria == "persona":
        return config.SEMEJANZA_PERSONA_RECONOCER, config.SEMEJANZA_PERSONA_MINIMA
    return config.SEMEJANZA_OBJETO_RECONOCER, config.SEMEJANZA_OBJETO_MINIMA


class Memoria:
    def __init__(self):
        self._candado = threading.Lock()
        self._indice: dict[str, tuple[np.ndarray, np.ndarray]] = {}   # tipo -> (matriz, ids)
        self._elementos: dict[int, dict] = {}                        # id -> {nombre, categoria}
        self._con_rostro: set[int] = set()
        self.version = 0

    # ------------------------------------------------------------ índice en memoria
    def recargar(self) -> None:
        with database.sesion() as con:
            elementos = {f["id"]: {"nombre": f["nombre"], "categoria": f["categoria"]}
                         for f in con.execute("SELECT id, nombre, categoria FROM elementos_memoria")}
            filas = con.execute("SELECT elemento_id, tipo, vector FROM huellas ORDER BY id").fetchall()
        indice = {}
        for tipo in ("apariencia", "rostro"):
            propias = [f for f in filas if f["tipo"] == tipo and f["elemento_id"] in elementos]
            if propias:
                indice[tipo] = (np.stack([de_bytes(f["vector"]) for f in propias]),
                                np.array([f["elemento_id"] for f in propias]))
        with self._candado:
            self._indice, self._elementos = indice, elementos
            self._con_rostro = set(indice["rostro"][1].tolist()) if "rostro" in indice else set()
            self.version += 1

    @property
    def total(self) -> int:
        return len(self._elementos)

    def _mejores(self, tipo: str, huella: np.ndarray | None, categoria: str) -> list[tuple[int, float]]:
        """Semejanza máxima por elemento de esa categoría, de mayor a menor."""
        if huella is None or tipo not in self._indice:
            return []
        matriz, ids = self._indice[tipo]
        sims = matriz @ huella
        mejor: dict[int, float] = {}
        for elemento, s in zip(ids.tolist(), sims.tolist()):
            if self._elementos.get(elemento, {}).get("categoria") == categoria and s > mejor.get(elemento, -1):
                mejor[elemento] = s
        return sorted(mejor.items(), key=lambda par: par[1], reverse=True)

    def comparar(self, huellas: Huellas, categoria: str) -> Coincidencia | None:
        """Elemento de la memoria que más se parece, o None si nada supera la semejanza mínima."""
        with self._candado:
            por_rostro = self._mejores("rostro", huellas.rostro, categoria) if categoria == "persona" else []
            por_apariencia = self._mejores("apariencia", huellas.apariencia, categoria)
            elementos, con_rostro = self._elementos, self._con_rostro

        def crear(par, por):
            reconocer, minima = umbrales(categoria, por)
            elemento, s = par
            if s < minima:
                return None
            return Coincidencia(elemento, elementos[elemento]["nombre"], s, por,
                                "reconocido" if s >= reconocer else "parecido")

        cara = crear(por_rostro[0], "rostro") if por_rostro else None
        if cara and cara.nivel == "reconocido":
            return cara
        cuerpo = None
        for par in por_apariencia[:3]:
            candidata = crear(par, "apariencia")
            if candidata is None:
                break
            # Si se ve la cara y la de este elemento no coincide, la ropa no basta.
            if huellas.rostro is not None and candidata.elemento_id in con_rostro:
                s_cara = dict(por_rostro).get(candidata.elemento_id, -1)
                if s_cara < config.SEMEJANZA_ROSTRO_MINIMA:
                    continue
            cuerpo = candidata
            break
        if cuerpo and cuerpo.nivel == "reconocido":
            return cuerpo
        return cara or cuerpo

    # ------------------------------------------------------------ escritura
    def ensenar(self, nombre: str, categoria: str, clase: str, recorte: Image.Image, huellas: Huellas,
                descripcion: str = "") -> int:
        """Crea un elemento nuevo con su foto de referencia y sus primeras huellas."""
        ahora = datetime.now()
        with database.sesion() as con:
            cur = con.execute(
                "INSERT INTO elementos_memoria (nombre, categoria, clase, descripcion, creado_en) "
                "VALUES (?, ?, ?, ?, ?)",
                (nombre.strip(), categoria, clase, descripcion.strip(), ahora.strftime("%Y-%m-%d %H:%M:%S")))
            elemento_id = int(cur.lastrowid)
            ruta = guardar_foto(recorte, elemento_id)
            con.execute("UPDATE elementos_memoria SET imagen_ruta = ? WHERE id = ?", (ruta, elemento_id))
            _insertar_huellas(con, elemento_id, huellas, "ensenanza")
        self.recargar()
        return elemento_id

    def agregar_vista(self, elemento_id: int, huellas: Huellas, origen: str = "ensenanza") -> int:
        """Suma otra vista (otro ángulo, otra luz) a un elemento existente."""
        with database.sesion() as con:
            if con.execute("SELECT 1 FROM elementos_memoria WHERE id = ?", (elemento_id,)).fetchone() is None:
                raise KeyError(elemento_id)
            n = _insertar_huellas(con, elemento_id, huellas, origen)
            _recortar_exceso(con, elemento_id)
        self.recargar()
        return n

    def aprender_de_deteccion(self, coincidencia: Coincidencia, huellas: Huellas, cuando: datetime) -> None:
        """Al reconocer algo: actualiza «visto por última vez» y, si la vista aporta algo
        nuevo (no es casi idéntica), la guarda para reconocerlo mejor la próxima vez (RF-08)."""
        with database.sesion() as con:
            con.execute("UPDATE elementos_memoria SET veces_visto = veces_visto + 1, ultima_deteccion = ? "
                        "WHERE id = ?", (cuando.strftime("%Y-%m-%d %H:%M:%S"), coincidencia.elemento_id))
        if coincidencia.nivel == "reconocido" and coincidencia.semejanza < PARECIDO_MAXIMO_PARA_AGREGAR:
            try:
                self.agregar_vista(coincidencia.elemento_id, huellas, "automatico")
            except KeyError:
                pass

    def actualizar(self, elemento_id: int, nombre: str | None = None, descripcion: str | None = None) -> bool:
        cambios, valores = [], []
        if nombre is not None:
            cambios.append("nombre = ?"); valores.append(nombre.strip())
        if descripcion is not None:
            cambios.append("descripcion = ?"); valores.append(descripcion.strip())
        if not cambios:
            return True
        with database.sesion() as con:
            cur = con.execute(f"UPDATE elementos_memoria SET {', '.join(cambios)} WHERE id = ?",
                              (*valores, elemento_id))
        self.recargar()
        return cur.rowcount > 0

    def borrar(self, elemento_id: int) -> bool:
        with database.sesion() as con:
            fila = con.execute("SELECT imagen_ruta FROM elementos_memoria WHERE id = ?", (elemento_id,)).fetchone()
            if fila is None:
                return False
            con.execute("UPDATE detecciones SET resultado = 'requiere_ensenanza', elemento_id = NULL "
                        "WHERE elemento_id = ? AND resultado = 'reconocido'", (elemento_id,))
            con.execute("DELETE FROM elementos_memoria WHERE id = ?", (elemento_id,))
        carpeta = config.MEMORIA_DIR / str(elemento_id)
        shutil.rmtree(carpeta, ignore_errors=True)
        self.recargar()
        return True

    # ------------------------------------------------------------ lectura
    def listar(self) -> list[dict]:
        with database.sesion() as con:
            filas = con.execute(
                "SELECT e.id, e.nombre, e.categoria, e.clase, e.descripcion, e.creado_en, e.ultima_deteccion, "
                "e.veces_visto, e.imagen_ruta IS NOT NULL AS tiene_foto, "
                "SUM(h.tipo = 'apariencia') AS huellas_apariencia, SUM(h.tipo = 'rostro') AS huellas_rostro "
                "FROM elementos_memoria e LEFT JOIN huellas h ON h.elemento_id = e.id "
                "GROUP BY e.id ORDER BY COALESCE(e.ultima_deteccion, e.creado_en) DESC").fetchall()
        salida = []
        for f in filas:
            d = dict(f)
            d["tiene_foto"] = bool(d["tiene_foto"])
            d["huellas"] = {"apariencia": d.pop("huellas_apariencia") or 0, "rostro": d.pop("huellas_rostro") or 0}
            salida.append(d)
        return salida

    def obtener(self, elemento_id: int) -> dict | None:
        return next((e for e in self.listar() if e["id"] == elemento_id), None)


def _insertar_huellas(con, elemento_id: int, huellas: Huellas, origen: str) -> int:
    n = 0
    for tipo, vector in (("apariencia", huellas.apariencia), ("rostro", huellas.rostro)):
        if vector is not None:
            con.execute("INSERT INTO huellas (elemento_id, tipo, vector, origen) VALUES (?, ?, ?, ?)",
                        (elemento_id, tipo, a_bytes(vector), origen))
            n += 1
    return n


def _recortar_exceso(con, elemento_id: int) -> None:
    """Deja como máximo HUELLAS_MAXIMO por tipo; se borran primero las automáticas más viejas."""
    for tipo in ("apariencia", "rostro"):
        filas = con.execute("SELECT id FROM huellas WHERE elemento_id = ? AND tipo = ? "
                            "ORDER BY origen = 'ensenanza' ASC, id ASC", (elemento_id, tipo)).fetchall()
        exceso = len(filas) - config.HUELLAS_MAXIMO
        for f in filas[:max(0, exceso)]:
            con.execute("DELETE FROM huellas WHERE id = ?", (f["id"],))


def guardar_foto(recorte: Image.Image, elemento_id: int) -> str:
    """Foto de referencia del elemento en la carpeta privada (RNF-05)."""
    carpeta = config.MEMORIA_DIR / str(elemento_id)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / "referencia.jpg"
    recorte.convert("RGB").save(ruta, "JPEG", quality=90)
    return ruta.relative_to(config.IMAGENES_DIR).as_posix()


def ruta_foto(relativa: str | None) -> Path | None:
    from .procesador import ruta_recorte_segura
    return ruta_recorte_segura(relativa or "")


memoria = Memoria()
