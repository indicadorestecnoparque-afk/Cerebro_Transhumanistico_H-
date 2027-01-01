# Cerebro H+ · Módulo de Visión (Fase 1)

Aplicativo web que se conecta al ESP32-S3-CAM, detecta personas y objetos, aprende lo nuevo
conversando con el operador y lo reconoce después por semejanza.

- **Backend:** Python 3.11+ con FastAPI (`backend/`)
- **Frontend:** HTML, CSS y JavaScript sin frameworks (`frontend/`)
- **Base de datos:** SQLite (`data/cerebro.db`, se crea sola)
- **Imágenes:** carpeta privada `data/imagenes/` (nunca se publica, RNF-05)

## Formas de abrirlo

- **Doble clic en `iniciar.bat`** → modo normal (rápido; la ventana negra queda minimizada).
- **`iniciar.bat dev`** → modo desarrollo: se reinicia solo al cambiar el código (más lento).
- **Acceso directo «Cerebro H+»** → modo aplicación, sin ventana negra.

## Dos formas de abrirlo (detalle)

| Forma | Cómo | Para qué |
|---|---|---|
| **Aplicación** | Acceso directo **Cerebro H+** del Escritorio (se crea una vez con `crear_acceso_directo.bat`) | Uso normal: sin ventana negra; se apaga solo al cerrar la ventana o con el botón de apagado. Registro en `data/registros/registro_AAAA-MM-DD.log` |
| **Pruebas** | Doble clic en `iniciar.bat` | Ver el registro en la ventana negra minimizada (también queda en `data/registros/`). Para recarga automática al programar: `iniciar.bat dev` |

## Cómo ejecutarlo (Windows)

**Opción rápida:** doble clic en `iniciar.bat`. La primera vez crea el entorno virtual e instala
las dependencias; después abre el servidor. Luego entre a <http://127.0.0.1:8000>.

**Opción manual** (en la terminal de VS Code / Orca, desde la carpeta del proyecto):

```bat
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

En Linux/macOS cambie `.venv\Scripts\activate` por `source .venv/bin/activate`.

## Modos de cámara

Copie `backend/.env.ejemplo` como `backend/.env` y elija:

| `MODO_CAMARA` | Qué hace |
|---|---|
| `simulador` (por defecto) | Genera imágenes de prueba. No necesita el ESP32. Si pone fotos `.jpg` en `data/simulador/`, las usa como si fueran la cámara. |
| `esp32` | Pide cada imagen a `ESP32_URL` + `/capture` (firmware *CameraWebServer* del ESP32). |

En cualquier modo el ESP32 también puede **enviar** imágenes con `POST /api/esp32/imagen`
(cuerpo = bytes JPEG).

En modo simulador aparece el botón **Pruebas (simulador)** para forzar: pérdida de conexión,
imagen dañada y modo AP. Sirve para probar y mostrar las pantallas P01 y P07.

## Pruebas con el ESP32-CAM (hardware real)

- `firmware/cerebro_cam/cerebro_cam.ino`: firmware para el ESP32-CAM (AI-Thinker) y, cambiando el modelo, para el ESP32-S3-CAM.
  Se conecta a la red, ofrece `/capture` y `/estado`, y si no encuentra la red crea la red **CerebroH-Config** para configurarla.
- `firmware/camera_web_server/`: copia del *CameraWebServer* de Espressif usada en las pruebas de hardware,
  con la red Wi-Fi en `credenciales_wifi.h` (no se sube a GitHub; ver `credenciales_wifi.ejemplo.h`).
- `backend/herramientas/probar_esp32.py`: diagnóstico de la cámara antes de conectarla al aplicativo.
- Paso a paso y casos de prueba: **[docs/GUIA_PRUEBAS_ESP32-CAM.md](docs/GUIA_PRUEBAS_ESP32-CAM.md)**.

## Pruebas automáticas

```bat
cd backend
pip install pytest
python -m pytest -q
```

Las pruebas fijan `MODO_CAMARA=simulador` por variable de entorno antes de importar la app
(ver `backend/tests/test_paso1.py`), así que corren igual sin importar qué tenga configurado
tu `backend/.env`. Si alguna vez quieres forzar otro modo al ejecutarlas, define la variable
de entorno `MODO_CAMARA` antes de llamar a `pytest` (la prueba usa `setdefault`, así que una
variable ya definida tiene prioridad).

## Estructura

```
cerebro-h/
├── backend/
│   ├── app/
│   │   ├── main.py            # arranque de FastAPI y publicación del frontend
│   │   ├── config.py          # configuración (.env)
│   │   ├── database.py        # esquema SQLite
│   │   ├── camara.py          # conexión con el ESP32 y estados (RF-01, RF-02, RF-03)
│   │   ├── simulador.py       # cámara simulada
│   │   └── routers/
│   │       └── dispositivo.py # /api/estado, /api/imagen/actual, /api/esp32/imagen...
│   ├── herramientas/
│   │   └── probar_esp32.py    # diagnóstico del ESP32 (fotos, tiempos, señal)
│   ├── tests/
│   ├── requirements.txt
│   └── .env.ejemplo
├── frontend/
│   ├── index.html
│   ├── css/styles.css         # sistema visual de los mockups
│   └── js/
│       ├── app.js             # menú, rutas y consulta del estado cada segundo
│       ├── api.js
│       ├── icons.js
│       └── views/             # una vista por pantalla (P01, P02/P07, P05, P06...)
├── firmware/
│   ├── cerebro_cam/cerebro_cam.ino      # firmware propio de la cámara (modo AP)
│   └── camera_web_server/               # copia del CameraWebServer usado en las pruebas
├── docs/
│   ├── GUIA_PRUEBAS_ESP32-CAM.md
│   ├── OBSERVACIONES_ALIMENTACION_Y_WIFI.txt
│   ├── INFORME_VALIDACION_PASO1.md
│   └── ESTRUCTURA.md
├── qa/                         # scripts de validación (capturas y evidencia no se suben a git)
└── data/                      # base de datos e imágenes (no se sube a git)
```

## API (paso 1)

| Método | Ruta | Uso |
|---|---|---|
| GET | `/api/estado` | Estado de conexión, última imagen, avisos y conteos (polling cada 1 s) |
| GET | `/api/imagen/actual` | Última imagen válida (JPEG) |
| POST | `/api/esp32/imagen` | El ESP32 envía una imagen |
| POST | `/api/conexion/reintentar` | Botón «Reintentar conexión» (P07-A) |
| POST | `/api/conexion/aviso/descartar` | Botón «Entendido» (P07-C) |
| POST | `/api/simulador/escenario` | Solo simulador: `normal`, `sin_conexion`, `modo_ap`, `imagen_danada` |

## API (paso 2 · detección)

| Método | Ruta | Uso |
|---|---|---|
| GET | `/api/estado` → `deteccion` | Objetos detectados (etiqueta, categoría, confianza, nivel, caja), tiempo de respuesta y estado del modelo |
| GET | `/api/imagen/analizada` | La imagen sobre la que se calcularon las cajas actuales |
| GET | `/api/detecciones?limite=&resultado=` | Historial de detecciones (RF-11), con conteos por resultado |
| GET | `/api/detecciones/{id}/recorte` | Recorte del elemento, leído de la carpeta privada (RNF-05) |
| GET | `/api/video` | Video en vivo (MJPEG) para el navegador, hasta `VIDEO_FPS_MAX` imágenes por segundo |
| GET / POST | `/api/camara/ajustes` | Ajustes de imagen del ESP32 (resolución, calidad, brillo, contraste, color, exposición) |
| POST | `/api/camara/ajustes/restablecer` | Vuelve a los valores recomendados |

El modelo es **YOLO26n** preentrenado (80 categorías COCO, enero de 2026) en formato ONNX,
ejecutado con ONNX Runtime en la CPU, sin PyTorch. Detalles, comparación con YOLO11n y
licencia en `docs/MODELOS.md`; cámara, video y ajustes de imagen en `docs/CAMARA_E_IMAGEN.md`;
pruebas del paso en `docs/GUIA_PRUEBAS_PASO2.md`.

## API (paso 3 · memoria por semejanza)

| Método | Ruta | Uso |
|---|---|---|
| GET | `/api/estado` → `deteccion.objetos[].memoria` | Elemento de la memoria que más se parece: nombre, semejanza, `reconocido` o `parecido`, por rostro o apariencia |
| POST | `/api/memoria/preparar` | Aparta el elemento elegido (seq + índice) mientras se escribe el nombre |
| GET | `/api/memoria/preparar/{token}/foto` | Vista previa de lo que se va a enseñar |
| POST | `/api/memoria` | Enseñanza rápida: nombre y descripción (con `token`, `seq`+`indice` o `deteccion_id`) |
| POST | `/api/memoria/{id}/vistas` | «Sí, es X»: suma otra vista al elemento |
| GET | `/api/memoria` · `/api/memoria/{id}` | Lista y detalle de lo aprendido |
| PATCH / DELETE | `/api/memoria/{id}` | Cambiar nombre o descripción / olvidar |
| GET | `/api/memoria/{id}/foto` | Foto de referencia (carpeta privada, RNF-05) |

Modelos, umbrales y licencias en `docs/MODELOS.md`; pruebas en `docs/GUIA_PRUEBAS_PASO3.md`.

Documentación interactiva: <http://127.0.0.1:8000/docs>

## Plan de desarrollo

| Paso | Contenido | Pantallas | Estado |
|---|---|---|---|
| 1 | Base, conexión, recepción de imágenes, menú, bienvenida, errores de conexión | P01, P02 (visor), P07, P05-B, P06-B | ✅ |
| 2 | Detección con YOLO, confianza, registro en el historial | P02-A, P02-B, P06-A (básico) | ✅ |
| 3 | Huella visual (CLIP + rostro) y reconocimiento por semejanza, enseñanza rápida | P02 (comparación), P05 (lista) | ✅ código · validación pendiente |
| 4 | Enseñanza conversacional con Ollama | P04 | ⏳ |
| 5 | Memoria (lista y detalle) e historial (tabla y filtros) | P05-A, P06-A | ⏳ |
| 6 | Perfil del operador, pruebas finales y ajustes | P08 | ⏳ |
