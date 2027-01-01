"""Base de datos SQLite de Cerebro H+.

Entidades mínimas de la ERS (sección 4, requisitos de datos):
- detecciones            (RF-11)
- elementos_memoria      (RF-08, RF-09, RF-10)
- conversaciones/mensajes (RF-07)
"""
import sqlite3
from contextlib import contextmanager

from .config import DB_PATH

ESQUEMA = """
CREATE TABLE IF NOT EXISTS elementos_memoria (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre           TEXT    NOT NULL,
    categoria        TEXT    NOT NULL CHECK (categoria IN ('persona', 'objeto')),
    descripcion      TEXT    DEFAULT '',
    caracteristicas  TEXT    DEFAULT '',
    huella           BLOB,                 -- embedding (CLIP / facial) para la semejanza
    imagen_ruta      TEXT,                 -- recorte de referencia en la carpeta privada
    creado_en        TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    ultima_deteccion TEXT
);

CREATE TABLE IF NOT EXISTS detecciones (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    etiqueta    TEXT    NOT NULL,          -- nombre específico o etiqueta genérica
    categoria   TEXT    NOT NULL,          -- persona | objeto
    resultado   TEXT    NOT NULL CHECK (resultado IN ('reconocido', 'requiere_ensenanza', 'incierto')),
    confianza   REAL    NOT NULL,
    imagen_ruta TEXT,
    elemento_id INTEGER REFERENCES elementos_memoria(id) ON DELETE SET NULL,
    fecha_hora  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS conversaciones (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    deteccion_id   INTEGER REFERENCES detecciones(id) ON DELETE SET NULL,
    elemento_id    INTEGER REFERENCES elementos_memoria(id) ON DELETE SET NULL,
    estado         TEXT    NOT NULL DEFAULT 'en_curso'
                   CHECK (estado IN ('en_curso', 'interrumpida', 'guardada')),
    creado_en      TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    actualizado_en TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS mensajes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversacion_id INTEGER NOT NULL REFERENCES conversaciones(id) ON DELETE CASCADE,
    rol             TEXT    NOT NULL CHECK (rol IN ('sistema', 'operador')),
    texto           TEXT    NOT NULL,
    campo           TEXT,                  -- tipo, color, rasgos, nombre...
    fecha_hora      TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS huellas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    elemento_id INTEGER NOT NULL REFERENCES elementos_memoria(id) ON DELETE CASCADE,
    tipo        TEXT    NOT NULL CHECK (tipo IN ('apariencia', 'rostro')),
    vector      BLOB    NOT NULL,          -- 512 números float32 normalizados (paso 3)
    origen      TEXT    NOT NULL DEFAULT 'ensenanza' CHECK (origen IN ('ensenanza', 'automatico')),
    creado_en   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_detecciones_fecha ON detecciones(fecha_hora DESC);
CREATE INDEX IF NOT EXISTS idx_huellas_elemento ON huellas(elemento_id);
CREATE INDEX IF NOT EXISTS idx_mensajes_conv ON mensajes(conversacion_id);
"""


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


@contextmanager
def sesion():
    """Uso: `with sesion() as con: con.execute(...)` (hace commit al salir)."""
    con = conectar()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


# Columnas agregadas después de la primera versión: se crean si la base de datos es anterior.
COLUMNAS_NUEVAS = {
    "elementos_memoria": {"clase": "TEXT DEFAULT ''", "veces_visto": "INTEGER NOT NULL DEFAULT 0"},
    "detecciones": {"semejanza": "REAL"},
}


def inicializar() -> None:
    with sesion() as con:
        con.executescript(ESQUEMA)
        for tabla, columnas in COLUMNAS_NUEVAS.items():
            existentes = {f["name"] for f in con.execute(f"PRAGMA table_info({tabla})")}
            for nombre, tipo in columnas.items():
                if nombre not in existentes:
                    con.execute(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}")


def contar(tabla: str) -> int:
    if tabla not in {"elementos_memoria", "detecciones", "conversaciones", "mensajes", "huellas"}:
        raise ValueError("Tabla no válida")
    with sesion() as con:
        return con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
