# Informe de validación · Cerebro H+ · Módulo de Visión · Fase 1 (Paso 2)

**Fechas de las pruebas:** 02/12/2026 (P2-01) y 06/12/2026 (las demás).
**Revisión de evidencias e informe:** 06/12/2026.
**Equipo:** Windows 10, Intel i3-4005U, 12 GB RAM, sin GPU. ONNX Runtime 1.32.0, modelo YOLO26n a 480 px.
**Hardware:** ESP32-CAM AI-Thinker con *CameraWebServer*, alimentado por el adaptador CP2102, en la red del celular (`http://192.168.15.45`).
**Ajustes durante las pruebas:** VGA, calidad alta, exposición para poca luz activada, `TIMEOUT_CONEXION=5`, `VIDEO_FPS_MAX=12`.
**Requisitos que se validan:** RF-04, RF-05, RF-06, RF-11, RNF-01, RNF-04 y RNF-05 (tareas T-21 a T-25) y las mejoras del paso 2 (T-48 a T-51).

---

## 1. Evidencias revisadas

| Archivo | Fecha y hora | Duración | Pruebas que cubre |
|---|---|---|---|
| `P2-01.webm` | 02/12 · 23:17 | 39 s | P2-01 |
| `P2-15.webm` | 06/12 · 14:31 | 47 s | P2-15 |
| `Deteccion_Bloque2_1.webm` | 06/12 · 18:26–18:36 | 9 min 32 s | P2-03, P2-06, P2-13/14 (cortes reales) |
| `Procesamiento_de_imagen.webm` | 06/12 · 18:43–18:47 | 4 min 4 s | P2-04, P2-05, P2-07 |
| `Bloque3_1.webm` | 06/12 · 19:15–19:27 | 11 min 55 s | P2-06, P2-08, P2-09, P2-10 |
| `Bloque4_1.webm` | 06/12 · 19:37–19:46 | 8 min 40 s | P2-10, P2-11, P2-12 |
| `Bloque5_1.webm` | 06/12 · 19:48–19:56 | 8 min 32 s | P2-13, P2-14 |

La ventana negra se cerró sin copiar su texto. El registro se **reconstruyó leyendo las
grabaciones** (368 líneas del servidor; solo lo que quedó en pantalla, así que es incompleto):
archivo `ventana_negra_2026-12-06_reconstruido.txt` de las evidencias. Desde esta versión el
registro se guarda solo en `data\registros\registro_AAAA-MM-DD.log` (ver sección 3).

**Capturas:** las 28 capturas de las pruebas (sacadas de los videos) y un informe con todas
las imágenes están en `C:\Proyectos\evidencias\paso-2\` (`INFORME_EVIDENCIAS_PASO2.pdf` y
`capturas\`). No se suben al repositorio porque muestran a personas reales. La columna
«Evidencia» indica el nombre de cada captura.

---

## 2. Resultados

| N.º | Prueba | Esperado | Obtenido | Estado | Evidencia |
|---|---|---|---|---|---|
| P2-01 | Arranque | Menos de ~30 s | **13 s** desde el doble clic hasta «Conectado». «Servidor listo en 2,0 s» (2,3 s el 06/12). Detector YOLO26n listo 1 s después | ✅ Aprobada | `P2-01_a…e` · `P2-01.webm` 0:13 → 0:26 |
| P2-02 | Video fluido | 8–12 img/s | **0 a 6 img/s, normalmente 1** (93 lecturas en pantalla); varias veces «modo foto» | ⚠️ No demostrada (entorno) | `P2-02_video_1_img_s_modo_foto` |
| P2-03 | Persona | Cuadro cian, confianza Alta/Media | Cuadro cian «Persona», **Alta 0,75** y **Alta 0,81**; chips Persona y «+ Requiere enseñanza» | ✅ Aprobada | `P2-03_persona_alta` |
| P2-04 | Objeto | Cuadro cian con el objeto y chip Objeto | «**Botella · Objeto**» en cian; también «Corbata · Objeto» Media 0,54 | ✅ Aprobada | `P2-04_botella_objeto` |
| P2-05 | Varios elementos | Un cuadro por elemento y «También: …» | «Personas y objetos detectados (2)», cuadros de persona y botella, «**También: botella**» | ✅ Aprobada | `P2-05_varios_tambien_botella` |
| P2-06 | Resultado incierto | Cuadro ámbar discontinuo, sugerencia, Baja, enseñar deshabilitado | «¿Botella? · Incierto», «Posible botella» **Baja 0,36**, sugerencia de luz, «Resultado incierto», «Enseñar (requiere detección clara)» deshabilitado | ✅ Aprobada | `P2-06_a_botella_incierta`, `P2-06_b_corbata_incierta` |
| P2-07 | Tiempo de respuesta (RNF-01) | Menor a 5 s | **0,2 a 1,6 s; mediana 0,5 s** (96 lecturas) | ✅ Aprobada | `P2-07_tiempo_respuesta` |
| P2-08 | Ajustes de imagen | «Aplicado en el dispositivo» y vuelve a lo recomendado | Brillo/contraste/color +2 y luego «Valores recomendados» (+1, +1, 0). Sin conexión muestra «Guardado. Se aplicará cuando el dispositivo esté conectado»; al volver, «**Aplicado en el dispositivo**» | ✅ Aprobada con observación | `P2-08_a…c` |
| P2-09 | Realce para la IA | «realce de imagen oscura» con poca luz | Aparece en escenas oscuras y la detección mejora | ✅ Aprobada | `P2-09_realce_imagen_oscura` |
| P2-10 | Historial (RF-11) | Filas con recorte, etiqueta, categoría, resultado, confianza y fecha; filtros | Correcto. Filtros Todos / Reconocidos / Requieren enseñanza / Inciertos funcionan | ✅ Aprobada | `P2-10_a_historial_751`, `P2-10_b_historial_802` |
| P2-11 | Sin registros repetidos | No se repite mientras está a la vista | **Fallaba con los cortes**: tras cada corte de más de 15 s se volvía a registrar lo que seguía a la vista («Persona» a las 18:37:49, 18:38:42, 18:39:17 y 18:40:04). Además el 75 % del historial eran lecturas inciertas sueltas (605 de 802) | ✅ Aprobada (corregida, ver Error 1) | `P2-11_registros_repetidos` |
| P2-12 | Privacidad (RNF-05) | Recortes en la carpeta; la web responde 404 | Carpeta `data\imagenes\detecciones\2026-12-06` con ~150 recortes. `…/data/imagenes/detecciones/2026-12-06/` y `…/184542_496341_persona.jpg` responden **{"detail":"Not Found"}** | ✅ Aprobada | `P2-12_a…c` |
| P2-13 | Desconexión | Aviso rojo, «Detección en pausa», imagen congelada sin cuadros | Exactamente así al quitar los 5 V (19:48:27) | ✅ Aprobada | `P2-13_desconexion` |
| P2-14 | Reconexión | Vuelve sola y reenvía ajustes | En el bloque 5 **no se pudo ver**: la ventana negra quedó en modo «Seleccionar» y Windows pausó el servidor (Error 2). Evidencia indirecta: en el mismo día hubo 77 recuperaciones automáticas, 12 de ellas después de que el ESP32 se reiniciara, con reenvío de ajustes (p. ej. 18:31:09, «9 de 9 cambios aceptados (0 ya estaban)») | ✅ Aprobada con observación | `P2-14_a…c` · registro reconstruido |
| P2-15 | Pruebas automáticas | 26/27 passed | **27 passed, 1 warning in 14,32 s** (el aviso es de una librería, no del aplicativo). Con las correcciones de este informe son **32** | ✅ Aprobada | `P2-15_27_passed` |

**Resumen:** 14 de 15 aprobadas (P2-08 y P2-14 con observación, P2-11 después de corregirla) y 1 no
demostrada por el entorno (P2-02). Todos los requisitos del paso 2 (RF-04, RF-05, RF-06, RF-11,
RNF-01, RNF-04, RNF-05) quedan cumplidos.

---

## 3. Errores encontrados y corregidos

### Error 1 · Registros repetidos después de cada corte (P2-11) · ✅ CORREGIDO
- **Qué pasaba:** el sistema registraba un elemento otra vez si no lo veía durante 15 s,
  contando también el tiempo de un corte de conexión. Con un corte por minuto, la misma persona
  quedaba registrada cada 30–50 s. Además, cualquier lectura incierta de una sola imagen
  («posible cama», «posible florero») creaba una fila.
- **Corrección** (`backend/app/procesador.py`):
  - el tiempo de ausencia solo avanza mientras llegan y se analizan imágenes (máximo 2 s por
    análisis), así un corte no cuenta como «se fue y volvió»;
  - un resultado incierto se registra solo si el mismo tipo sale en dos imágenes seguidas.
- **Pruebas nuevas:** `test_incierto_se_registra_solo_si_se_confirma` y
  `test_corte_de_conexion_no_cuenta_como_ausencia`.

### Error 2 · Un clic en la ventana negra pausaba el servidor (P2-14) · ✅ CORREGIDO
- **Qué pasaba:** en Windows, un clic dentro de la ventana negra activa la «selección rápida»; el
  título cambia a «Seleccionar …» y Windows detiene el programa hasta pulsar una tecla. El
  aplicativo se quedó «sin conexión» y sin historial durante todo el bloque 5, aunque el ESP32
  estuviera bien.
- **Corrección** (`backend/app/registro.py`): al arrancar se desactiva la selección rápida de esa
  ventana.

### Error 3 · El registro de la ventana negra se perdía al cerrarla · ✅ CORREGIDO
- **Corrección:** todo lo que muestra la ventana negra se guarda también en
  `data\registros\registro_AAAA-MM-DD.log` (un archivo por día; se conservan 30 días). El modo
  aplicación usa el mismo archivo. Se quitaron los códigos de color que se veían como `←[32m`
  (`--no-use-colors` en `iniciar.bat`) y se ocultaron del registro las peticiones de miniaturas
  del historial.
- **Pruebas nuevas:** `test_registro_se_guarda_en_archivo_del_dia`,
  `test_registro_conserva_solo_los_ultimos_dias` y `test_preparar_consola_no_falla_fuera_de_windows`.

Resultado después de las correcciones: **32 passed**.

---

## 4. Observaciones del entorno (no son fallas del código)

1. **Red y alimentación.** 77 cortes en 81 minutos (mínimo contado), 12 reinicios del ESP32 por
   bajo voltaje y 31 veces «0 de 9 cambios aceptados» (el ESP32 seguía mandando imágenes de vez en
   cuando pero no contestaba las órdenes). Detalle en la sección 6 de
   `docs/OBSERVACIONES_ALIMENTACION_Y_WIFI.txt`.
2. **Video lento (P2-02).** Con la red del celular, el CP2102, poca luz y «Exposición para poca
   luz» activada, el ESP32 entregó 1–2 img/s. El código no limita el video (el tope es 12 img/s).
3. **Ajustes que tardan (P2-08).** Mientras el ESP32 no contesta, el panel muestra «Aplicando…» o
   «Guardado. Se aplicará cuando el dispositivo esté conectado»; se aplicaron al recuperar la
   comunicación.
4. **Detecciones dudosas por poca luz.** En la penumbra el modelo confundió objetos («posible
   inodoro», «posible cama»). Se marcan como inciertos, que es lo esperado; con la corrección del
   Error 1 ya no llenan el historial.

---

## 5. Decisión

**Paso 2 cerrado con observaciones**, igual que el paso 1. La detección, los niveles de
confianza, la visualización, el historial, la privacidad y el tiempo de respuesta están
validados con el ESP32 real.

Queda pendiente, para cuando haya fuente de 5 V / 2 A y una red estable (no bloquea el paso 3):
- repetir **P2-02** (video fluido) con buena luz, CIF / calidad media y `TIMEOUT_CONEXION=8`;
- repetir **P2-14** (quitar y volver a poner los 5 V) con la versión corregida;
- firmware propio (T-40), que también resuelve que el servidor del ESP32 deje de contestar.
