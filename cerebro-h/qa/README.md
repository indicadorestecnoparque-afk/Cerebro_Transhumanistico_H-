# qa/ — Validación del Paso 1

Scripts y evidencia de la validación de QA del Paso 1 (ver `INFORME_VALIDACION_PASO1.md`).
No forman parte del aplicativo; no se cargan ni se importan desde `backend/` ni `frontend/`.

## Requisitos para volver a correr el recorrido visual

Los scripts de captura (`recorrido.py`, `verificar_ventana_pequena.py`, `capturar_desconexion.py`)
usan [Playwright](https://playwright.dev/python/) sobre el mismo entorno virtual del backend.
No está en `backend/requirements.txt` porque es solo para QA, no para el aplicativo:

```bat
cd backend
.venv\Scripts\python -m pip install playwright
.venv\Scripts\python -m playwright install chromium
```

Luego, con el servidor backend corriendo en `127.0.0.1:8000`:

```bat
backend\.venv\Scripts\python qa\recorrido.py
```

## Contenido

- `recorrido.py` — recorrido completo de pantallas (presentación, conexión, las 6 vistas,
  escenarios del simulador, ventana pequeña con la guía AP).
- `verificar_ventana_pequena.py` — verificación puntual del *scroll* en ventana pequeña.
- `capturar_desconexion.py` — captura puntual de `#/deteccion` (usado en la prueba de
  desconexión/reconexión real del ESP32).
Las capturas e imágenes que generan estos scripts (`capturas/`, `evidencia/`) no se guardan
dentro de `qa/`: están en `evidencias\paso-1\validacion\` (fuera de este
repositorio, nunca se sube a GitHub).
