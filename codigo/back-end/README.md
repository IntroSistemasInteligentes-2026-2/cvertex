# CVertex FastAPI

El código está integrado en el paquete `app`.

| Carpeta | Responsabilidad |
| --- | --- |
| `domain/` | Contratos de lotes, tipos de diagnóstico, resultados de voz y similitud y protocolos de entrevista. Los modelos HTTP de Pydantic también viven aquí. |
| `service/recomendacion/` | TF-IDF, E5, requisitos, validación de referencias, diagnóstico y evaluación. El sufijo `_lote` identifica funciones que mantienen la interfaz de diccionarios del recomendador original. |
| `service/entrevistas/`, `service/voz/` | Generación, evaluación y transcripción. |
| `useCase/` | Preparación y evaluación de entrevistas e integración de voz con las respuestas. |
| `exceptions/` | Excepciones de contratos, inferencia y transcripción. |
| `configuration/`, `clients/` | Configuración de proveedores y cliente local GGUF. |
| `script/` | Herramientas de línea de comandos para piloto y revisión de muestras. |

Los imports del antiguo paquete `cvertex.*` pasan a `app.*`. Para invocar los scripts, usa
`python -m app.script.piloto` o `python -m app.script.muestra_externa` con `--help`.

Desde la carpeta que contiene pyproject.toml, ejecuta en PowerShell:

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m pip install -e ".[backend,extraccion]"
.\.venv312\Scripts\python.exe -m uvicorn main:app --reload
```

Abre http://127.0.0.1:8000/docs para acceder a la API.

Para usar POST /skills, coloca la carpeta completa de Jobicy junto a main.py
o configura JOBICY_MODEL_DIR. Si ya tienes el modelo descargado, puedes
reutilizarlo. Para descargar la revisión usada en la integración anterior:

```powershell
.\.venv312\Scripts\python.exe -m pip install huggingface-hub
.\.venv312\Scripts\hf.exe download jobicy/job-skills-extractor --revision 3507dae643c4027901c9508f4b1f9bec294fc4a5 --local-dir job-skills-extractor
```

POST /recomendaciones usa TF-IDF y el catálogo incluido por defecto.
E5, Whisper y los LLM requieren sus dependencias y modelos por separado.
