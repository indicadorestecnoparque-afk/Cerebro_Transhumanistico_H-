# Guía de pruebas · Paso 3 (memoria por semejanza)

Requisitos que se validan: RF-08 (acumular perfil), RF-09 (comparar por semejanza), RF-10
(mostrar el perfil reconocido), RF-12 (lo nuevo requiere enseñanza), RNF-01 (tiempo de
respuesta) y RNF-05 (imágenes y huellas privadas).
Tareas de la matriz: T-26, T-27 y T-28.

## Antes de empezar
1. Actualice el código (`git pull` en `C:\Proyectos\cerebro-h`). Esta versión trae tres modelos
   nuevos (unos 90 MB): la primera actualización tarda un poco más.
2. Abra `iniciar.bat`. En `data\registros\registro_AAAA-MM-DD.log` (o en la ventana negra) debe
   aparecer, unos segundos después de «Detector listo»:
   - `Memoria lista: CLIP ViT-B/32 (4 bits) + rostro ArcFace · 0 elementos aprendidos`
3. Buena luz. Para las personas, que la cara se vea de frente a unos 50 cm–1,5 m.
4. Tenga a mano: dos objetos del mismo tipo pero distintos (por ejemplo dos botellas o dos
   tazas) y, si es posible, una segunda persona.

> Qué es «enseñanza rápida»: en este paso se le pone nombre y una descripción corta a lo que ve
> la cámara. La conversación con preguntas de seguimiento (Ollama) llega en el paso 4.

## Pruebas

| N.º | Prueba | Cómo hacerla | Resultado esperado |
|---|---|---|---|
| P3-01 | Memoria lista | Mire el registro al arrancar y el pie de «Procesamiento» | «Memoria lista…» en el registro; en Procesamiento: «Memoria vacía» |
| P3-02 | Enseñar un objeto | Muestre una botella. En «Comparación con la memoria» pulse **+ Enseñar al sistema**, escriba un nombre (p. ej. «Termo azul») y una descripción, y pulse **Guardar en la memoria** | Se ve la vista previa del recorte; mensaje «"Termo azul" quedó en la memoria» |
| P3-03 | Reconocer el objeto (RF-09, RF-10) | Retire la botella 20 s y vuelva a mostrarla, en otra posición | Cuadro **verde** «Termo azul · NN %»; franja con el nombre y chip **Reconocido**; tarjeta «Reconocido: Termo azul» |
| P3-04 | Dos objetos parecidos | Muestre la otra botella (que no se enseñó) | No dice «Termo azul» (o dice «¿Es Termo azul?» sin confirmar). Anote el porcentaje |
| P3-05 | Lo nuevo requiere enseñanza (RF-12) | Muestre un objeto distinto (celular, taza) | «Sin coincidencia… Puede enseñárselo» y chip «+ Requiere enseñanza» |
| P3-06 | Enseñar una persona con rostro | Párese de frente con buena luz, pulse **+ Enseñar al sistema** | La vista previa muestra «**Rostro visible**»; al guardar: «Se guardó también su rostro» |
| P3-07 | Reconocer a la persona | Salga 20 s y vuelva; luego cámbiese algo de ropa (chaqueta, gorra) | Cuadro verde con su nombre; con la cara visible lo reconoce «por el rostro» aunque cambie la ropa |
| P3-08 | Otra persona | Que pase otra persona (o una foto de otra persona en el celular) | No la reconoce como la primera |
| P3-09 | «¿Es X?» y confirmar (RF-08) | Cuando aparezca «¿Es X?» (de lado, lejos o con poca luz), pulse **Sí, es X** | Mensaje «se sumó esta vista»; después lo reconoce mejor en esa posición |
| P3-10 | Memoria (P05) | Vaya a **Memoria** | Una tarjeta por elemento con foto, nombre, descripción, «Rostro», vistas guardadas, veces reconocido y última vez |
| P3-11 | Cambiar nombre y olvidar | En Memoria: **Cambiar nombre** y guarde; luego **Olvidar** uno | El nombre cambia también en Detección; al olvidar desaparece y ya no se reconoce |
| P3-12 | Historial | Vaya a **Historial** → filtro **Reconocidos** | Filas con el nombre propio, chip «Reconocido» y el porcentaje |
| P3-13 | Privacidad (RNF-05) | En Chrome: `http://127.0.0.1:8000/data/imagenes/memoria/1/referencia.jpg` | `{"detail":"Not Found"}` (la foto solo se ve dentro del aplicativo) |
| P3-14 | Tiempo de respuesta (RNF-01) | Con un elemento reconocido, mire el pie de «Procesamiento» | «Tiempo de respuesta» menor a 5 s (se espera menos de 1,5 s) |
| P3-15 | Pruebas automáticas | En `backend`: `.venv\Scripts\python -m pytest -q tests` | **42 passed** |

## Qué anotar (para ajustar los umbrales)
En P3-03, P3-04, P3-07 y P3-08 anote el porcentaje que muestra el cuadro. Con esos números se
ajustan los umbrales de `backend\.env` (`SEMEJANZA_*`, ver `docs/MODELOS.md`):
- Si confunde dos cosas distintas (P3-04 / P3-08 dicen el nombre equivocado) → subir RECONOCER.
- Si no reconoce algo ya enseñado (P3-03 / P3-07) → enseñarle otra vista o bajar un poco RECONOCER.

## Cómo registrar las evidencias
Guarde todo en `C:\Proyectos\evidencias\paso-3\`:
- `videos\` → una grabación por bloque, como en el paso 2.
- `registro\` → copia de `data\registros\registro_AAAA-MM-DD.log` del día de la prueba.
- Una nota con los porcentajes anotados.

## Si algo falla
| Síntoma | Causa probable | Solución |
|---|---|---|
| «La memoria no está disponible» | Faltan los modelos nuevos o la actualización quedó a medias | `git pull` otra vez; revise que en `backend\modelos\` estén `huella_clip_vitb32_q4.onnx`, `rostro_scrfd_500m.onnx` y `rostro_arcface_mbf.onnx` |
| «Cargando la memoria…» más de 30 s | Equipo lento al cargar los modelos | Espere; revise el registro por errores |
| «Esa imagen ya no está disponible» al enseñar | Se tardó en pulsar el botón y la imagen cambió | Pulse otra vez **Enseñar al sistema** |
| «Sin rostro: se reconocerá por la apariencia» | Cara de lado, lejos, tapada o con poca luz | Mire a la cámara, acérquese y mejore la luz antes de enseñar |
| El PC se pone lento | Huellas calculadas muy seguido | `RECONOCER_INTERVALO=2` en `backend\.env` |
| Confunde dos elementos | Umbral bajo para esos objetos | Ver «Qué anotar» |
