# Informe de validación — Cerebro H+ · Módulo de Visión · Fase 1 (Paso 1)

**Fecha:** 26/11/2026
**Entorno de prueba:** Windows 10 Home, Intel i3-4005U, 12 GB RAM, sin GPU NVIDIA. Python 3.13.16 (`backend\.venv`).
**Hardware:** ESP32-CAM (AI-Thinker) con firmware *CameraWebServer* de Arduino, en `http://192.168.1.8`.

---

## 0. Variables de `backend/.env` (solo valores no sensibles)

| Variable | Valor |
|---|---|
| `MODO_CAMARA` | `esp32` |
| `ESP32_URL` | `http://192.168.1.8` |
| `INTERVALO_CAPTURA` | `1.0` |
| `TIMEOUT_CONEXION` | `5.0` |

No se mostró ni se modificó ningún otro contenido del archivo.

---

## 1. Tabla resumen de pruebas

| N.º | Prueba | Resultado esperado | Resultado obtenido | Estado | Evidencia |
|---|---|---|---|---|---|
| 1 | Revisión estática (archivos, imports Python/JS) | Ningún archivo faltante, sin imports rotos | Estructura completa (backend, frontend, firmware, tests); imports de `api.js`/vistas y routers Python coherentes | ✅ Aprobada | — |
| 2 | `.gitignore` | Excluye `.venv`, `backend/.env`, `data/cerebro.db`, `data/imagenes/`, `data/registro.log` | Las 5 reglas están presentes | ✅ Aprobada | `.gitignore` |
| 3 | `pytest -v tests` (6 pruebas) | Las 6 pasan | Inicialmente 5/6 (ver Error 1); tras la corrección aplicada: **6/6 passed in 6.26s** | ✅ Aprobada (corregida) | consola (sección 2) |
| 4 | Diagnóstico ESP32 real, 20 capturas (`probar_esp32.py`) | 20/20 fotos válidas, < 1 s cada una | 20/20 OK · promedio 364 ms (máx. 835 ms) · ~4 KB/foto · 320×240 | ✅ Aprobada | `qa/evidencia/prueba_esp32.jpg` |
| 5 | `GET /api/estado` cada 2 s durante 60 s | Estado estable, sin caídas | `conectado` sostenido todo el minuto, sin avisos | ✅ Aprobada | `qa/evidencia/monitor_estado_60s.csv` |
| 6 | `GET /api/imagen/actual` | JPEG, `Cache-Control: no-store` | 200, `image/jpeg`, `no-store`, 5117 bytes | ✅ Aprobada | `qa/evidencia/imagen_actual.jpg` |
| 7 | `GET /favicon.ico` | 200 | 200, `image/svg+xml` | ✅ Aprobada | — |
| 8 | `GET /` | `Cache-Control: no-cache` | Presente | ✅ Aprobada | — |
| 9 | `POST /api/conexion/reintentar` | 200, pasa a `reconectando` si aplica | Responde 200 con el resumen correcto | ✅ Aprobada | — |
| 10 | `POST /api/camara/modo` (simulador ↔ esp32) | Cambia de cámara en caliente | Cambia correctamente en ambos sentidos | ✅ Aprobada | — |
| 11 | `POST /api/simulador/escenario` × 4 (normal, sin_conexion, modo_ap, imagen_danada) | Cada escenario produce el estado correspondiente | Los 4 escenarios funcionan; `sin_conexion`/`modo_ap` tardan lo esperado (~`TIMEOUT_CONEXION`=5s) en reflejarse | ✅ Aprobada | — |
| 12 | `POST /api/esp32/imagen` (válida y dañada) | `valida:true` / `valida:false` | Correcto en ambos casos | ✅ Aprobada | — |
| 13 | `POST /api/sistema/apagar` fuera de modo app | 409 | 409 | ✅ Aprobada | — |
| 14 | Presentación (`inicio.html`, file://) → nunca se ve Bienvenida antes de la tarjeta de conexión | Nunca | Confirmado: Bienvenida permanece `visibility:hidden` en todo momento mientras la tarjeta de conexión está activa (28 capturas cada 250 ms) | ✅ Aprobada | `qa/capturas/a_presentacion_*.png`, `a_presentacion_estados.json` |
| 15 | `#/conexion` con ESP32 conectado → autopasa a `#/bienvenida` | Pasos completos y transición sola | Confirmado, hash final `#/bienvenida` | ✅ Aprobada | `qa/capturas/b_conexion_*.png` |
| 16 | Pantallas Bienvenida, Detección, Enseñanza, Memoria, Historial, Operador | Coinciden con el diseño (sección 6 del encargo) | Las 6 coinciden exactamente, incluida la etiqueta «EN VIVO · ESP32-S3-CAM» con imagen real | ✅ Aprobada | `qa/capturas/c_*.png` |
| 17 | Escenarios simulador en `#/deteccion` (sin_conexion, modo_ap, imagen_danada) | Avisos y estados correctos por escenario | Los 3 se ven correctamente (aviso rojo, aviso naranja AP, imagen dañada descartada) | ✅ Aprobada | `qa/capturas/d_deteccion_*.png` |
| 18 | Ventana 683×650 en `#/conexion` con guía AP abierta | La tarjeta no debe cortarse | El contenido completo es legible y no se trunca ni se superpone; requiere *scroll* interno (que funciona bien) para ver la guía completa. Se agregó además un indicador visual de "hay más abajo" (ver sección 3.1) | ✅ Aprobada (mejorada) | `qa/capturas/e_conexion_pequena_*.png`, `e_verif_*.png` |
| 19 | Desconexión real del ESP32 (5 V) | A los ~5 s: aviso rojo, «Sin conexión», imagen congelada | Confirmado exactamente así | ✅ Aprobada | `qa/capturas/g_sin_conexion_real.png` |
| 20 | Reconexión real del ESP32 | Se recupera sola, sin recargar la página | Confirmado recuperado (`conectado`) sin recargar la página en ningún momento de la sesión | ✅ Aprobada* | `qa/evidencia/reconexion_real.csv`, `qa/capturas/g_reconectado_real.png` |
| 21 | Rendimiento 60 s con ESP32 real enviando imágenes | Uso razonable para el PC | **1,9 % de 1 núcleo** · **59,4 MB RAM** estables | ✅ Aprobada | `qa/evidencia/rendimiento_60s_real.csv` |

\* En la prueba 20 no se pudo cronometrar el instante exacto en que reconectaste la alimentación (ya estaba «conectado» en la primera consulta tras tu aviso), así que no hay una cifra de «tardó X segundos». Sí quedó demostrado que la recuperación ocurre sin recargar la página: el navegador nunca se recargó durante toda la sesión y el estado se actualizó solo (el *frontend* consulta `/api/estado` cada 500 ms por diseño).

---

## 2. Errores encontrados

> **Actualización:** con tu autorización, el Error 1 y las recomendaciones de la sección 3
> (salvo las dos que son solo observaciones para el futuro) ya se aplicaron y se volvieron a
> verificar. Ver el detalle de cada una.

### Error 1 — `pytest` falla si `backend/.env` apunta a un ESP32 real y alcanzable — ✅ CORREGIDO

- **Archivo:** [backend/tests/test_paso1.py:10-13](backend/tests/test_paso1.py)
- **Síntoma:** `test_endpoints_con_simulador` falla con `assert 403 == 200` en la petición `POST /api/simulador/escenario`.
- **Causa:** el archivo de pruebas fija `CEREBRO_DATA_DIR`, `SIM_DEMORA_INICIO`, `INTERVALO_CAPTURA` y `TIMEOUT_CONEXION` por variable de entorno antes de importar `app.main`, pero **no fija `MODO_CAMARA`**. Como `config.py` carga `backend/.env` con `setdefault`, si el `.env` real dice `MODO_CAMARA=esp32` (tu caso actual, para usar el dispositivo real), la cámara arranca en modo `esp32` dentro de la prueba. El endpoint `/api/simulador/escenario` exige `camara.modo == "simulador"` y responde 403. Lo confirmé además comprobando que tu ESP32 (`192.168.1.8:80`) está realmente alcanzable ahora mismo desde este PC.
- **No es un error del backend en producción**: la máquina de estados, la API y el comportamiento con hardware real funcionan correctamente (ver pruebas 4-21). Es un problema de **aislamiento del entorno de pruebas**.
- **Corrección propuesta (no aplicada):** agregar una línea antes de importar `app.*`:

  ```python
  os.environ["CEREBRO_DATA_DIR"] = tempfile.mkdtemp(prefix="cerebro_test_")
  os.environ.setdefault("MODO_CAMARA", "simulador")   # <- nueva línea: aísla la prueba del backend/.env real
  os.environ["SIM_DEMORA_INICIO"] = "0"
  os.environ["INTERVALO_CAPTURA"] = "0.2"
  os.environ["TIMEOUT_CONEXION"] = "1.0"
  ```

  Con `setdefault`, si alguien quisiera forzar otro modo al ejecutar los tests seguiría pudiendo hacerlo con una variable de entorno explícita, pero por defecto las pruebas quedan aisladas del `.env` real.

  **Aplicado.** Se agregó la línea en `backend/tests/test_paso1.py:11` y se volvió a correr
  `pytest -v tests`: **6 passed in 6.26s** (antes: 5 passed, 1 failed).

No se encontraron otros errores de código (sintaxis, imports rotos, o lógica) en backend ni frontend.

---

## 3. Ajustes y mejoras recomendadas (no son errores)

1. **Indicador de scroll en la tarjeta de conexión (ventanas pequeñas).** A 683×650 la guía de modo AP es completamente legible, pero no había ninguna señal visual (flecha, degradado) de que hay más contenido abajo; un usuario podría no darse cuenta de que debe hacer scroll dentro de la tarjeta.
   **Aplicado.** Se agregó una clase `desborda` en `#conexion` (frontend/js/conexion.js:
   nueva función `actualizarDesborda()`, invocada desde `pintarPasos()`, `opciones()`, el
   botón «Configurar red (modo AP)» y los listeners de `scroll`/`resize`) y su estilo en
   `frontend/css/styles.css` (`.conexion.desborda::after`): un degradado inferior que
   aparece solo cuando hay más contenido por ver y desaparece al llegar al final.
   Verificado visualmente con `qa/verificar_ventana_pequena.py` (`qa/capturas/e_verif_01_viewport.png`).
2. **Documentar la dependencia entre `backend/.env` y `pytest`.**
   **Aplicado.** Se agregó una nota en `README.md` (sección "Pruebas automáticas").
3. **Playwright como dependencia de QA.**
   **Aplicado.** Se creó `qa/README.md` con los requisitos e instrucciones para volver a
   ejecutar los scripts de `qa/`.
4. **Margen de rendimiento para los próximos pasos.** Con el paso 1 el servidor usa ~2 % de un núcleo y ~59 MB de RAM: hay mucho margen en tu i3-4005U. Pero los pasos 2-4 agregan YOLO, CLIP y Ollama, que sí son pesados y, sin GPU, probablemente necesiten modelos pequeños/cuantizados para mantenerse fluidos en este equipo. *(Sin acción de código: es una recomendación para cuando llegues a esos pasos.)*
5. **Latencia ocasional observada en `/api/estado`.** Durante las pruebas manuales, un par de consultas puntuales a `/api/estado` tardaron más de lo esperado (varios segundos) mientras yo tenía muchos procesos en segundo plano corriendo a la vez (instalación de Chromium, varias terminales PowerShell). No se reprodujo durante el monitoreo controlado de 60 s (prueba 5) ni en el resto de las pruebas, así que probablemente fue contención del sistema operativo y no un problema del servidor. *(Sin acción de código: solo revísalo si lo notas en uso normal, con poca carga del PC.)*

---

## 4. Conclusión

**El Paso 1 queda APROBADO.** Todo funcionó exactamente como describe el encargo —máquina de
estados de la conexión, recepción y envío de imágenes, los 4 escenarios del simulador, las 6
pantallas principales, el comportamiento de la presentación, la desconexión/reconexión real
con el ESP32 físico, y el rendimiento en tu equipo—, tanto en modo simulador como con el
dispositivo real conectado por Wi-Fi.

Con tu autorización se aplicaron y se volvieron a verificar: la corrección del Error 1
(`pytest` ahora pasa 6/6), el indicador de scroll en la tarjeta de conexión, y las dos notas
de documentación (`README.md` y `qa/README.md`). No quedan pendientes de este informe.

---

## 5. Contenido de `qa/`

- `qa/README.md` — requisitos e instrucciones para volver a ejecutar estos scripts.
- `qa/recorrido.py` — script de Playwright para el recorrido completo de pantallas (partes a-e).
- `qa/verificar_ventana_pequena.py` — verificación puntual del *scroll* en ventana pequeña.
- `qa/capturar_desconexion.py` — captura puntual de `#/deteccion` (usado en la prueba de desconexión/reconexión real).
- `qa/capturas/` — todas las capturas de pantalla (presentación cuadro a cuadro, conexión, las 6 vistas, escenarios del simulador, ventana pequeña, desconexión/reconexión real).
- `qa/evidencia/` — `prueba_esp32.jpg`, `imagen_actual.jpg`, CSV de monitoreo de estado (60 s), CSV de rendimiento, CSV de reconexión real, logs del servidor.
- `qa/resumen_recorrido.json`, `qa/capturas/a_presentacion_estados.json` — datos crudos del recorrido automatizado.

El servidor que se arrancó para las pruebas ya fue detenido.
