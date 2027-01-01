# Cierre del Paso 1 — GitHub

Fecha: 2026-11-29

## 1. Estructura final

```
C:\Proyectos\
├── Cerebro-H\                          ← repositorio Git (privado en GitHub)
│   ├── backend\        FastAPI (.venv y .env no se suben)
│   ├── frontend\
│   ├── firmware\
│   │   ├── cerebro_cam\cerebro_cam.ino       (firmware propio, modo AP; AP_CLAVE de
│   │   │                                      pruebas, cambiarla antes de producción)
│   │   └── camera_web_server\                (copia del CameraWebServer de las pruebas)
│   │        ├── camera_web_server.ino
│   │        ├── credenciales_wifi.h          ← real, NO se sube (.gitignore)
│   │        └── credenciales_wifi.ejemplo.h  ← plantilla, sí se sube
│   ├── docs\
│   │   ├── GUIA_PRUEBAS_ESP32-CAM.md
│   │   ├── OBSERVACIONES_ALIMENTACION_Y_WIFI.txt   (ruta del firmware actualizada)
│   │   ├── INFORME_VALIDACION_PASO1.md             (copia; original también en qa\)
│   │   ├── ESTRUCTURA.md
│   │   └── CIERRE_PASO1.md             (este archivo)
│   ├── qa\             scripts de validación (capturas/evidencia ya no viven aquí)
│   ├── data\           cerebro.db e imagenes\ (no se suben)
│   ├── .gitignore, iniciar.bat, Cerebro H+.vbs, crear_acceso_directo.bat, README.md
│
├── documentacion\                      ← fuera del repositorio
│   ├── diseno-mockups\                 (22 capturas de diseño de pantallas)
│   └── Cerebro H+ - 3. Matriz de Requerimientos.xlsx
│
├── evidencias\                         ← fuera del repositorio, nunca a GitHub
│   ├── INDICE_EVIDENCIAS.md
│   └── paso-1\
│       ├── capturas\                   (C13a/b/c + app\Pruebas_conectividad\ + app\Pruebas_inicializacion\)
│       ├── videos\                     (9 videos renombrados)
│       ├── validacion\                 (qa\capturas + qa\evidencia originales)
│       └── diagnostico\                (vacía por ahora)
│
└── _por_revisar\                       ← nada se borró; todo lo dudoso quedó aquí
    ├── version-anterior-2026-11-16\    (versión vieja que ya estaba en C:\Proyectos\Cerebro-H\)
    ├── CameraWebServer\                (copia limpia del ejemplo oficial, sin usar)
    ├── consultas\                      (3 capturas de dudas de código)
    └── OneDrive-original-2026-11-29\   (ver sección 3)
```

## 2. Qué se movió, renombró o quedó en `_por_revisar`

- **Movidas con éxito** (relocadas, ya no están en OneDrive): `Documentacion\` y
  `Capturas_pruebas\` → repartidas entre `docs\`, `documentacion\` y `evidencias\` según el
  plan acordado.
- **Renombradas**: los 9 videos de prueba (ver `evidencias\INDICE_EVIDENCIAS.md`); el `.ino`
  de `CameraWebServer_Cerebro` → `camera_web_server.ino`.
- **Credenciales extraídas**: ssid/clave del `.ino` → `firmware\camera_web_server\credenciales_wifi.h`
  (no se sube; hay plantilla `credenciales_wifi.ejemplo.h`).
- **A `_por_revisar\`**: la versión vieja (16/11) que ya estaba en `C:\Proyectos\Cerebro-H\`,
  la copia limpia de `CameraWebServer` (sin credenciales), y las 3 capturas de "Codigo\"
  (consultas de código, no son evidencia de prueba).
- **Capturas de diseño** (22, antes en `Capturas_pruebas\Diseño\`) → `documentacion\diseno-mockups\`.
- **Capturas de la app** (8 + 17, antes en `Pruebas con la app\`) → `evidencias\paso-1\capturas\app\`,
  con sus nombres originales (no se inventó numeración C01–C12).

## 3. Aviso: dos carpetas no se pudieron borrar del OneDrive original

Al mover `Firmware\` y `cerebro-h\` desde OneDrive, Windows reportó **"acceso denegado"** /
**"el elemento está en uso"**. Las copié completas y verificadas (tamaños de archivo
confirmados) a `_por_revisar\OneDrive-original-2026-11-29\`, pero **no borré los originales**
en OneDrive — ni por la regla de no borrar nada, ni porque el sistema bloquea los borrados
automáticos. Quedaron así duplicadas en:

```
...\Programacion\cerebro-h\      ← original, aún en OneDrive
...\Programacion\Firmware\       ← original, aún en OneDrive
```

## 4. Resultado de las pruebas

- `backend\.venv` creado e instaladas las dependencias de `requirements.txt` + `pytest`.
- `pytest -q tests`: **6 de 6 pruebas pasaron**.
- Servidor arrancado con `uvicorn`: `GET /api/estado` → `200 OK`; página principal → `200 OK`.
  Servidor detenido correctamente después de la verificación.
- Confirmado que `backend\.env` y `data\` (incluyendo `cerebro.db`) se copiaron (sin mostrar
  el contenido del `.env`).

## 5. GitHub

- Repositorio: **<https://github.com/jfsierra9825-ui/cerebro-h>**
- Visibilidad confirmada: **Private**
- Commit único: *"Paso 1: base del sistema, conexión con el ESP32-CAM e imágenes (validado)"*
  (54 archivos, rama `main`).
- Revisión de seguridad antes del commit: sin `backend/.env`, sin `.venv`, sin `data/cerebro.db`
  ni `data/imagenes`, sin `qa/capturas` ni `qa/evidencia`, sin `credenciales_wifi.h`, sin
  imágenes `.jpg/.png` de cámara, y el nombre de la red Wi-Fi no aparece en ningún archivo
  subido (verificado con `git grep`).

## 6. Qué debes verificar tú mismo

- **Compilar el firmware** `firmware\camera_web_server\camera_web_server.ino` en el Arduino
  IDE (botón ✓ Verificar) — no se pudo comprobar automáticamente porque `arduino-cli` no
  está instalado en este equipo.
- **`AP_CLAVE`** en `firmware\cerebro_cam\cerebro_cam.ino` sigue con el valor de pruebas
  (`cerebroh123`) por decisión tuya; queda con una advertencia en el código y en
  `docs\ESTRUCTURA.md` para cambiarla antes de producción.
- **Las dos carpetas duplicadas en OneDrive** (sección 3) — bórralas cuando puedas si ya no
  las necesitas ahí.
- Revisar `evidencias\INDICE_EVIDENCIAS.md` y decirme si falta alguna prueba o si alguna
  descripción no es correcta.
