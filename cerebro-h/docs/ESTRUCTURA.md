# Estructura del proyecto

## Fuera de este repositorio (`C:\Proyectos\`)

Este repositorio (`Cerebro-H\`) vive junto a tres carpetas que **no se suben a GitHub**:

```
C:\Proyectos\
├── Cerebro-H\        ← este repositorio Git
├── documentacion\     ← mockups de diseño y matriz de requerimientos
├── evidencias\        ← fotos y videos privados de las pruebas (nunca a GitHub)
└── _por_revisar\      ← todo lo que no tenía un lugar claro (nada se borró)
```

- `documentacion\diseno-mockups\`: capturas de pantalla del diseño de las pantallas (no son
  evidencia de prueba).
- `documentacion\Cerebro H+ - 3. Matriz de Requerimientos.xlsx`.
- `evidencias\INDICE_EVIDENCIAS.md`: tabla con cada prueba, archivo, fecha y resultado.
- `evidencias\paso-1\`: capturas, videos y registros del Paso 1 (ver ese índice).
- `_por_revisar\version-anterior-2026-11-16\`: una versión más vieja del proyecto que ya
  estaba en `C:\Proyectos\Cerebro-H\` antes de esta reorganización (reemplazada por la
  versión actual, conservada por si se necesita algo de ella).
- `_por_revisar\CameraWebServer\`: copia limpia del ejemplo oficial de Espressif, sin usar.
- `_por_revisar\consultas\`: capturas de pantalla de dudas/consultas de código (no son
  evidencia de prueba ni diseño).

## Dentro de este repositorio

```
Cerebro-H/
├── backend/                   Servidor FastAPI
│   ├── app/                   Código de la aplicación (main, config, camara, database, simulador,
│   │                          detector, procesador, ajustes_camara, routers/)
│   ├── modelos/               yolo26n.onnx (en uso) y yolo11n.onnx (respaldo) — ver docs/MODELOS.md
│   ├── herramientas/          probar_esp32.py — diagnóstico de la cámara
│   ├── tests/                 Pruebas automáticas (pytest)
│   ├── .env                   Configuración local (NO se sube a GitHub)
│   ├── .env.ejemplo           Plantilla de configuración (sí se sube)
│   └── requirements.txt
├── frontend/                  HTML/CSS/JS sin frameworks
├── firmware/
│   ├── cerebro_cam/           Firmware propio del ESP32-CAM, con modo AP de configuración.
│   │                          AP_CLAVE queda con el valor de pruebas: cambiarlo antes de
│   │                          usar el dispositivo en producción.
│   └── camera_web_server/     Copia del CameraWebServer de Espressif usada en las pruebas
│       ├── credenciales_wifi.h          ← red y clave reales (NO se sube a GitHub)
│       └── credenciales_wifi.ejemplo.h  ← plantilla sin datos reales (sí se sube)
├── qa/                        Scripts de validación visual (Playwright)
│                              Las capturas y evidencia que generan NO se guardan aquí:
│                              están en evidencias\paso-1\validacion\
├── docs/                      Esta carpeta
│   ├── GUIA_PRUEBAS_ESP32-CAM.md
│   ├── OBSERVACIONES_ALIMENTACION_Y_WIFI.txt
│   ├── INFORME_VALIDACION_PASO1.md   (copia; el original también queda en qa/)
│   ├── GUIA_PRUEBAS_PASO2.md  Pruebas de la detección (paso 2)
│   ├── MODELOS.md             Modelo YOLO: versión, comparación, licencia, mejoras futuras
│   ├── CAMARA_E_IMAGEN.md     Video, ajustes de imagen, límites de la cámara y recomendación OV5640
│   └── ESTRUCTURA.md          Este archivo
├── data/                      Base de datos e imágenes (NO se sube a GitHub)
│                              data/imagenes/detecciones/AAAA-MM-DD/ guarda los recortes privados
│                              data/ajustes_camara.json guarda los ajustes de imagen
├── .gitignore
├── iniciar.bat, Cerebro H+.vbs, crear_acceso_directo.bat
└── README.md
```

## Qué nunca se sube a GitHub (ver `.gitignore`)

- `backend/.env`
- `backend/.venv/`
- `data/cerebro.db`, `data/imagenes/`, `data/simulador/*`
- `qa/capturas/`, `qa/evidencia/` (ya no se generan aquí, pero se deja la regla por seguridad)
- `firmware/**/credenciales_wifi.h`
