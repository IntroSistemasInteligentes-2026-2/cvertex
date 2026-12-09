# Incremento 08 · Fases 1 y 2: voz y entrevista

## Alcance

En la Fase 1, `cvertex.voz` convierte un archivo de audio a texto estructurado. En la Fase 2, `cvertex.integracion_voz` convierte una transcripción confirmada en respuesta de entrevista. El entrevistador del Notebook 07 continúa recibiendo y devolviendo texto; no se modificaron sus generadores ni evaluadores, y no se implementaron grabación de micrófono, TTS ni frontend.

## Dependencia y preparación

El grupo opcional `voz` fija `faster-whisper==1.2.1`; no se incluye en la instalación base. La [versión publicada en PyPI](https://pypi.org/project/faster-whisper/1.2.1/) declara Python 3.9 o superior. El entorno de referencia de CVertex es Python 3.12 en Windows 11. La [API oficial de esa versión](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/README.md) admite `WhisperModel(..., device="cpu", compute_type="int8")` y devuelve un generador de segmentos y metadatos; la inferencia ocurre al consumir el generador. PyAV decodifica el audio y aporta las bibliotecas FFmpeg incluidas en el paquete, sin exigir un ejecutable FFmpeg del sistema.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,voz]"
$env:CVERTEX_AUDIO_PRUEBA = "C:\ruta\a\grabacion_es.wav"
$env:CVERTEX_WHISPER_MODELO = "base"
$env:CVERTEX_WHISPER_IDIOMA = "es"
$env:CVERTEX_WHISPER_TIPO_COMPUTO = "int8"
```

El modelo `base` es **multilingüe**; no uses `base.en` para español. El dispositivo de esta fase es `cpu`, con `int8` predeterminado o `float32` si el equipo no admite `int8`. `CVERTEX_WHISPER_IDIOMA=auto` permite detectar el idioma; la configuración inicial fija `es`. Se aceptan WAV PCM y otros formatos que PyAV pueda decodificar. Para una prueba, graba manualmente una frase corta en español con la herramienta que prefieras y expórtala como WAV PCM. CVertex no activa el micrófono.

La [documentación oficial](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/README.md) indica que cargar un modelo por tamaño puede descargar pesos desde Hugging Face. Para evitar descargas inesperadas, CVertex usa `local_files_only=True` por defecto. Solo si decides descargar `base` en la primera carga, configura `CVERTEX_WHISPER_PERMITIR_DESCARGA=1`; la descarga es independiente de Ollama y de Qwen3. Luego puedes volver a `0` para usar la caché local. Si los pesos faltan con la descarga desactivada, se registra `modelo_no_disponible` en vez de presentar una respuesta válida.

## Módulo y contrato

[`voz.py`](../src/cvertex/voz.py) expone `ConfiguracionSTT`, `Transcriptor.transcribir`, `confirmar_transcripcion` y `exportar_transcripciones`. `MotorSTT` es una interfaz mínima para sustituir el proveedor; `FasterWhisperMotor` implementa la [API `WhisperModel` de v1.2.1](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/faster_whisper/transcribe.py). La importación de faster-whisper se difiere hasta transcribir. El módulo verifica existencia, tamaño y estructura de WAV antes de cargar el modelo; consume todos los segmentos y registra duración y tiempo cuando están disponibles. Ante archivo, modelo o inferencia fallidos devuelve un registro `fallida` sin texto confirmable.

[`contratos_voz.py`](../src/cvertex/contratos_voz.py) valida el archivo nuevo `transcripciones.json` con el contenedor habitual:

```json
{"version_esquema":"1.0.0","registros":[{"transcripcion_id":"transcripcion_<uuid>","audio_ref":"ruta/al/audio.wav","texto_transcrito":"...","texto_final":null,"idioma":"es","origen_idioma":"configurado","modelo":"base","dispositivo":"cpu","tipo_computo":"int8","estado_procesamiento":"generada","estado_confirmacion":"pendiente","segmentos":[{"inicio":0.0,"fin":1.2,"texto":"..."}],"duracion_audio_segundos":1.2,"tiempo_transcripcion_segundos":0.8,"advertencias":[],"error":null}]}
```

`transcripcion_id` es único en el archivo; `audio_ref` identifica el archivo usado. `texto_transcrito` es la salida automática y debe coincidir con la concatenación de los segmentos. `texto_final` es `null` mientras no haya confirmación. `idioma` y `origen_idioma` indican si se usó el idioma configurado o uno detectado; pueden ser `null` en un fallo previo a la detección. `modelo`, `dispositivo`, `tipo_computo`, duración, tiempo, advertencias y error permiten auditar la ejecución. El validador comprueba tipos, rangos, segmentos, IDs duplicados y coherencia entre los estados.

| Procesamiento | Confirmación | Significado | Texto final |
| --- | --- | --- | --- |
| `generada` | `pendiente` | Texto automático sin aprobación | `null` |
| `generada` | `confirmada` | Aprobación explícita sin cambios | Igual al automático |
| `generada` | `corregida` | Corrección explícita | Texto corregido distinto |
| `fallida` | `no_aplica` | No hay transcripción utilizable | `null` |

`confirmar_transcripcion` requiere una llamada explícita y solo acepta registros `generada` y `pendiente`. Una transcripción vacía o fallida no puede confirmarse. El archivo del Notebook 07 conserva su propio contrato sin cambios.

## Notebook 08

Abre [08_interfaz_voz.ipynb](../notebooks/08_interfaz_voz.ipynb) desde la raíz o `notebooks/`. Selecciona un archivo con `CVERTEX_AUDIO_PRUEBA` o una transcripción ya guardada con `CVERTEX_TRANSCRIPCIONES_JSON`. Verás el texto automático, los segmentos y los metadatos; un audio nuevo se exporta en un directorio nuevo de `salidas/voz/`. Sin audio ni transcripción disponible, la integración se detiene.

Para **simular** una revisión explícita en el notebook, establece `CVERTEX_SIMULAR_CONFIRMACION=1`. Con `CVERTEX_TEXTO_CORREGIDO="texto corregido"` simula una corrección; sin esa variable, simula confirmación sin cambios. Estas variables no representan una interacción real del candidato y están desactivadas por defecto. El JSON se exporta sin sobrescribir ejecuciones anteriores.

## Pruebas y resultado de la Fase 1

`tests/test_voz.py` contiene 12 pruebas con dobles del motor STT, sin descargar pesos. Después de la primera entrega se verificó una inferencia **real** en Windows 11, Python 3.12, faster-whisper 1.2.1, Whisper `base` multilingüe, español, CPU e INT8. El audio `datos/audio/prueba_es.wav` duró 16,21 s y la transcripción tardó 22,242 s. El registro está en `salidas/voz/20261206T060611473056Z_e74fd02c/transcripciones.json`. La salida comienza «probando, probando audio» y permanece `generada/pendiente`; no es una respuesta a la pregunta de entrevista. El entorno necesitó PyAV 18.1.0 por una incompatibilidad observada con PyAV 19. Los pesos de Whisper deben estar en caché o descargarse explícitamente.

## Fase 2: integración con entrevistas

### Arquitectura y contratos

`cvertex.integracion_voz` es el puente independiente del motor STT. `respuesta_desde_transcripcion` recibe un registro, el conjunto `transcripciones.json`, una entrevista y una pregunta. Solo usa `texto_final` para construir los seis campos del contrato público `respuestas_entrevista.json` 1.0.0: `respuesta_id`, `entrevista_id`, `pregunta_id`, `texto_respuesta`, `origen_respuesta="voz"` y `transcripcion_id`. El JSON de transcripciones también conserva su versión 1.0.0. No se cambió ningún esquema ni el código de `GeneradorReglas`, `EvaluadorReglas`, `GeneradorLLM` o `EvaluadorLLM`.

`validar_vinculos_voz` comprueba los contratos y versiones, IDs únicos, existencia de entrevista y pregunta, existencia y unicidad de la transcripción referida, estados `generada` y `confirmada`/`corregida`, e igualdad exacta entre `texto_respuesta` y `texto_final`. Rechaza un registro distinto del que figura en el conjunto validado. Una respuesta textual sigue admitida sin transcripciones. `evaluar_respuestas` acepta ahora el parámetro opcional `transcripciones` y valida el vínculo antes de llamar al evaluador textual; `exportar_resultados_entrevista` vuelve a verificarlo antes de escribir. `preparar_entrevista` admite la modalidad `voz` ya definida en el contrato de solicitudes. Los motores siguen recibiendo únicamente texto.

La transcripción no contiene campos propios de entrevista. El vínculo se guarda en la respuesta derivada y el registro STT original se exporta por separado. Un frontend futuro tendrá que pedir confirmación real al candidato y después invocar el mismo adaptador; `CVERTEX_SIMULAR_CONFIRMACION=1` solo sirve para una demostración controlada.

### Ejecutar el Notebook 08

Para reutilizar una transcripción y evitar otra inferencia de Whisper, establece `CVERTEX_TRANSCRIPCIONES_JSON`. `CVERTEX_TRANSCRIPCION_ID` elige un registro cuando el archivo contiene varios. Sin esa fuente, el notebook transcribe `CVERTEX_AUDIO_PRUEBA`. Ninguna ruta pendiente se confirma automáticamente. El motor de evaluación se selecciona con `CVERTEX_ENTREVISTA_MOTOR=reglas` o `llm`; Qwen3 conserva `CVERTEX_OLLAMA_MODELO` y `CVERTEX_OLLAMA_URL`.

Esta prueba reproducible usa **datos sintéticos, no una inferencia STT real ni una confirmación humana**:

```powershell
$env:CVERTEX_TRANSCRIPCIONES_JSON = 'datos/sinteticos/entrevistas/transcripciones_voz.json'
$env:CVERTEX_SIMULAR_CONFIRMACION = '1'
$env:CVERTEX_ENTREVISTA_MOTOR = 'reglas' # o 'llm' con Ollama disponible
```

Ejecuta `notebooks/08_interfaz_voz.ipynb` con el kernel `.venv`. El notebook fija una pregunta de prueba mediante `GeneradorReglas` y pasa la respuesta a `EvaluadorReglas` o `EvaluadorLLM`, según la configuración. Revisa que el texto responda a la pregunta antes de usar una grabación propia. Cada ejecución crea un directorio nuevo en `salidas/entrevistas/<motor>/` con `entrevistas.json`, `evaluaciones_respuesta.json`, `resumenes_entrevista.json`, `respuestas_entrevista.json`, `transcripciones_utilizadas.json` e `integracion_voz.json`. Los tres primeros y la respuesta usan los contratos existentes; el último es un registro auxiliar de trazabilidad. La fuente de transcripción no se modifica.

### Pruebas verificadas el 6 de diciembre de 2026

La suite completa pasó con `.venv\Scripts\python.exe -m pytest -q`: **217 pruebas y 10 subpruebas**. `tests/test_integracion_voz.py` aporta 11 pruebas: confirmación, corrección, conversión, coexistencia texto/voz, evaluación con reglas y un evaluador simulado, referencias y duplicados, versiones inválidas, texto alterado, estados pendientes o fallidos y protección en exportación. Las pruebas automatizadas no descargaron Whisper ni llamaron a Ollama.

**Prueba A, reglas, transcripción sintética:** `salidas/entrevistas/reglas/20261206T062216651277Z_c3054195/`. Pregunta: «Para el cargo Analista de datos junior, describe cómo aplicarías la habilidad python y cómo verificarías el resultado». Respuesta simulada: «En un proyecto de práctica usé Python con pandas para limpiar una tabla de ventas. Identifiqué duplicados y fechas nulas, eliminé las filas duplicadas y marqué valores faltantes. Verifiqué el resultado comparando el número de filas antes y después porque necesitaba detectar pérdidas inesperadas; documenté los cambios en un reporte». Una evaluación válida: pertinencia 1, cobertura 1, razonamiento 2, claridad 2. El evaluador de reglas no detectó la verificación expresada como comparación de filas, una limitación de sus heurísticas. El resumen registra `respuestas_evaluadas=1`; entrevista `en_curso` por dos preguntas sin responder.

**Prueba B, Qwen3 real, misma transcripción sintética:** `salidas/entrevistas/llm/20261206T062304852670Z_f12c56e1/`. Modelo local `qwen3:4b-instruct-2507-q4_K_M`. Una evaluación válida: pertinencia 2, cobertura 2, razonamiento 2, claridad 2; `fallos_inferencia=[]` y `preguntas_pendientes=[]` para la respuesta enviada. Las citas por criterio en `integracion_voz.json` son fragmentos exactos de `texto_respuesta`, incluidos «En un proyecto de práctica usé Python con pandas para limpiar una tabla de ventas.» y «Verifiqué el resultado comparando el número de filas antes y después porque necesitaba detectar pérdidas inesperadas;». No señaló omisiones. Sugirió precisar cómo Python participa directamente en la verificación. El resumen marca una respuesta evaluada y dos preguntas restantes pendientes; la entrevista está `en_curso`. Esta prueba demuestra evaluación real de Qwen3 sobre **texto confirmado de forma simulada**, no audio transcrito por Whisper para esa pregunta.

Una tercera ejecución cargó el registro de Whisper real con confirmación desactivada: imprimió `generada/pendiente` y detuvo la integración sin crear respuesta. El audio dice «probando…» y no corresponde semánticamente a la pregunta de Python, así que tampoco debe confirmarse como esa respuesta.

### Limitaciones y siguiente paso

La confirmación del notebook es simulada y necesita una acción real del candidato en el frontend futuro. Falta grabar una respuesta hablada coherente con una pregunta, transcribirla realmente, revisarla y confirmar su texto para verificar la cadena completa con audio. Las calificaciones de Qwen3 siguen siendo inferencias y requieren revisión humana cuando se usen fuera de este prototipo. La Fase 2 está **funcional como integración de contratos y evaluación textual**; la demostración integral con audio de entrevista real queda pendiente.
