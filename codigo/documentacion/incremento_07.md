# Incremento 07 · Entrevista escrita inicial

El [notebook 07](../notebooks/07_entrevista_texto.ipynb) lee un perfil y una vacante versionados del conjunto sintético, prepara tres preguntas ancladas a requisitos explícitos, lee respuestas escritas de ejemplo y exporta `entrevistas.json`, `evaluaciones_respuesta.json` y `resumenes_entrevista.json` en `salidas/entrevistas/`.

## Ejecutar

Con el entorno de desarrollo del [README](../README.md), abre el notebook desde la raíz o desde `notebooks/` y ejecuta todas las celdas. Usa `datos/sinteticos/entrevistas/solicitudes_entrevista.json` y `respuestas_entrevista.json` como entradas. No lee ni altera los rankings. Las tres salidas usan `version_esquema: "1.0.0"` y el contenedor `registros`.

La lógica reside en [`cvertex.entrevista_texto`](../src/cvertex/entrevista_texto.py). [`cvertex.contratos_entrevista`](../src/cvertex/contratos_entrevista.py) valida los cinco tipos de archivo. `preparar_entrevista` comprueba las versiones exactas y exige entre tres y cinco preguntas. `evaluar_respuestas` valida que cada respuesta corresponda a una pregunta de esa entrevista y devuelve la entrevista actualizada, las evaluaciones y un resumen. `exportar_resultados_entrevista` valida estructuras y referencias antes de escribir las tres salidas mediante archivos temporales por destino.

## Alcance de las reglas

`GeneradorReglas` usa exclusivamente habilidades requeridas y un mínimo positivo de experiencia declarado por la vacante. Si no hay requisitos explícitos, informa un error. Cuando hay menos requisitos que preguntas, repite el requisito con otro ángulo; conserva el requisito evaluado y la rúbrica de cada pregunta. Las referencias a perfil y vacante incluyen ID y versión. La sesión requiere acceso a esas versiones estables; esta fase no implementa persistencia de historial.

`EvaluadorReglas` es una **línea base textual**, no una evaluación semántica ni una medición de competencia profesional. La pertinencia recibe como máximo 1 porque una coincidencia literal no prueba calidad técnica. Cobertura, razonamiento y claridad usan señales visibles como longitud, mención de verificación, conectores y puntuación. Un texto sin mención literal del requisito o demasiado breve queda **pendiente**: no se crea una evaluación para esa respuesta, la entrevista permanece `en_curso`, y el resumen registra la pregunta pendiente. Si no hay evaluaciones, `respuestas_evaluadas` es 0 y los cuatro promedios son `null`. Este límite puede dejar pendiente una respuesta válida expresada con sinónimos; requiere revisión humana.

Los comentarios de fortalezas y omisiones describen únicamente señales detectadas en el texto. Los puntajes provisionales no constituyen una decisión de contratación. Los archivos de ejemplo son ficticios. La fase 07 solo procesa `origen_respuesta: "texto"` con `transcripcion_id: null`. El validador acepta la estructura futura de voz, pero el flujo rechaza evaluarla hasta que el notebook 08 compruebe la confirmación de la transcripción.

## Fase 2: adaptadores LLM locales

El modelo elegido es [Qwen3 4B Instruct 2507 Q4_K_M para Ollama](https://ollama.com/library/qwen3%3A4b-instruct-2507-q4_K_M). La variante instruct está orientada a seguir instrucciones, admite español dentro de su soporte multilingüe, tiene licencia Apache 2.0 y su descarga publicada es de 2,5 GB. La RAM necesaria depende del contexto y del equipo; el adaptador usa 4096 tokens de contexto, temperatura 0 y un máximo de 1024 tokens de respuesta. [Ollama permite solicitar JSON con un esquema](https://docs.ollama.com/capabilities/structured-outputs) mediante `POST /api/chat`. El cliente usa solo la biblioteca estándar de Python; no instala Ollama ni descarga el modelo.

Para ejecutarlo cuando Ollama y el modelo estén disponibles:

```powershell
ollama pull qwen3:4b-instruct-2507-q4_K_M
$env:CVERTEX_ENTREVISTA_MOTOR = "llm"
# Selecciona el kernel Python 3.12 del proyecto y ejecuta el notebook 07.
```

El comando `ollama pull` es una preparación manual opcional; **no se ejecutó durante esta implementación**. Se pueden configurar `CVERTEX_OLLAMA_URL` (predeterminado `http://127.0.0.1:11434`), `CVERTEX_OLLAMA_MODELO` y `CVERTEX_OLLAMA_TIMEOUT` (300 segundos por defecto). Antes de inferir, el notebook consulta `/api/tags`: exige que el modelo exacto esté instalado y registra su digest si Ollama lo proporciona. Si no hay servidor o modelo, el modo `llm` falla de forma explícita y guarda el error; el modo `reglas` sigue siendo independiente.

[`GeneradorLLM`](../src/cvertex/entrevista_llm.py) recibe perfil y vacante versionados, requisitos explícitos y cantidad de preguntas. Exige JSON con los IDs y órdenes esperados, 3–5 preguntas, rúbricas completas y requisitos presentes en la vacante. Cada pregunta debe mencionar su requisito. [`EvaluadorLLM`](../src/cvertex/entrevista_llm.py) recibe pregunta, rúbrica, respuesta y contexto versionado. Exige 0–2 por criterio. El código divide la respuesta en fragmentos literales identificados como `E1`, `E2`, etc.; el modelo debe elegir un ID existente por puntaje, fortaleza y sugerencia. El adaptador recupera y verifica el texto exacto antes de exportarlo. Esta estructura es **interna** y no altera el contrato público `1.0.0`.

Una omisión no puede citar lo que falta. Internamente contiene `criterio`, un `elemento_esperado` copiado literalmente de esa rúbrica, `tipo` (`ausencia` o `no_determinable`) y `explicacion`. El contrato público conserva `omisiones` como lista de textos que incluyen esos datos. El evaluador exige una omisión para cada puntaje parcial y rechaza una ausencia que contradiga un puntaje 2. También rechaza dos contradicciones textuales acotadas: pertinencia 0 cuando la respuesta describe afirmativamente el uso del requisito en la tarea, y cobertura 2 si la pregunta pide un reporte que la respuesta ni menciona. Son filtros conservadores, no una verificación general de corrección técnica. Una salida inválida recibe **un único** intento de corrección con el error concreto; dos salidas inválidas dejan esa respuesta `pendiente` y registran ambos fallos. Los errores del transporte se informan explícitamente.

Ambos adaptadores implementan las interfaces `GeneradorPreguntas` y `EvaluadorRespuesta`. [`seleccionar_motores`](../src/cvertex/entrevista_llm.py) elige `reglas` o `llm` sin duplicar el flujo `preparar_entrevista` → `evaluar_respuestas`. Las entradas se envían como JSON en un mensaje de datos separado del mensaje de sistema, que ordena ignorar instrucciones incrustadas. Esto reduce el riesgo de instrucciones maliciosas en la entrada; **no garantiza** que el modelo las ignore siempre. Deben revisarse las preguntas y los juicios antes de usarlos en un contexto real.

Las salidas del notebook van a `salidas/entrevistas/<motor>/<id_ejecucion>/`, sin sobrescribir los ejemplos anteriores. Los tres archivos del contrato 1.0.0 mantienen su estructura. `configuracion_ejecucion.json` es un archivo separado con motor, modelo, digest, versiones de prompt, parámetros, IDs/versiones de entrada, tiempos, errores y limitaciones. En modo LLM también conserva citas por criterio, omisiones estructuradas y fallos por intento para auditar los puntajes; no guarda el perfil. `respuestas_controladas.json` conserva las respuestas ficticias usadas en esa ejecución. Los datos originales de entrada siguen intactos.

### Resultado de una ejecución local

En la prueba local del 5 de diciembre de 2026, la API de Ollama tenía el modelo configurado y generó tres preguntas que pasaron las validaciones de estructura y referencias. La [ejecución exportada](../salidas/entrevistas/llm/20261206T033939224504Z_04ae5b22/) dejó las tres respuestas pendientes: el modelo devolvió etiquetas como `contexto_claro` en lugar de citas literales de la respuesta, por lo que se rechazaron sus puntajes. La entrevista quedó `en_curso`, `respuestas_evaluadas` fue 0 y los promedios quedaron en `null`. Esto confirma la comunicación real y la generación de preguntas, pero **no** valida aún la evaluación semántica del modelo. Las preguntas y rúbricas producidas también requieren revisión humana de su calidad.

### Corrección y pruebas reales posteriores

El diagnóstico identificó cuatro causas: el esquema pedía citas para omisiones (algo ausente no se puede citar), permitía `sugerencia_mejora: null` incluso cuando el modelo marcaba `evaluada`, el validador limitaba a 300 caracteres una cita de respuesta completa y Qwen3 escribía etiquetas o paráfrasis en lugar de fragmentos exactos. Las respuestas sintéticas originales, además, están redactadas en futuro y no contestan por completo a preguntas reales que piden ejemplos pasados. El notebook usa ahora respuestas ficticias controladas alineadas con las preguntas y conserva las entradas originales.

La [ejecución con SQL parcial y prompt v7](../salidas/entrevistas/llm/20261206T042636852676Z_b1acf809/) demostró el límite semántico: el candidato describió una consulta `SELECT`, pero no su uso en el reporte pedido. Qwen3 propuso cobertura 2 y, tras recibir el error, cobertura 0. Ambos puntajes contradicen partes visibles de la respuesta o la pregunta; el adaptador dejó SQL pendiente. El resumen registró 2/3 respuestas evaluadas y `estado: en_curso`. Una ejecución anterior con prompt v6 había producido una omisión explicada a partir de la rúbrica, pero con cobertura 0 y un ID interno dentro del texto público; ese resultado motivó la validación adicional y **no se considera una evaluación fiable**.

La [ejecución final real con prompt v8](../salidas/entrevistas/llm/20261206T043346443796Z_d6b355a7/) usó el mismo Qwen3 instalado y respuestas controladas completas. Generó tres preguntas: un ejemplo de limpieza o reporte con Python, un ejemplo de extracción y reporte con SQL, y meses de experiencia con una tarea concreta. Las respuestas correspondientes describieron limpieza de ventas con pandas y comprobación de filas; consulta SQL con `SELECT`, `WHERE`, `GROUP BY` y comparación de totales; y seis meses de análisis con tareas de Python y SQL. Son **datos ficticios para la prueba**, no experiencia verificada de una persona.

| Pregunta | Pertinencia | Cobertura | Razonamiento | Claridad | Evidencia literal y mejora |
| --- | ---: | ---: | ---: | ---: | --- |
| Python | 2 | 2 | 2 | 2 | «Identifiqué duplicados y fechas nulas»; propone precisar el uso del reporte. |
| SQL | 2 | 2 | 2 | 2 | «Seleccioné fecha y producto con SELECT»; propone precisar la contribución al seguimiento. |
| Experiencia | 2 | 2 | 2 | 2 | «Tuve seis meses de experiencia en análisis de datos.»; propone detallar el impacto de las tareas. |

El archivo `configuracion_ejecucion.json` registra digest del modelo, prompts, fragmentos literales elegidos, **0 fallos de inferencia en esa ejecución**, 64,46 segundos para preguntas y 80,15 segundos para evaluación. `entrevistas.json`, `evaluaciones_respuesta.json` y `resumenes_entrevista.json` conservaron `1.0.0`; el resumen mostró `finalizada`, 3 respuestas evaluadas, promedios 2 y ninguna pendiente. El [modo reglas](../salidas/entrevistas/reglas/20261206T043621889242Z_12186562/) también se ejecutó independientemente con las entradas originales.

Esta prueba demuestra un **prototipo funcional con respuestas completas**, no un calificador autónomo fiable para todas las respuestas. Qwen3 osciló entre 0 y 2 para una respuesta SQL parcial; las comprobaciones actuales solo detectan contradicciones acotadas. En la ejecución final no hubo omisiones, por lo que el formato de omisión está cubierto por pruebas simuladas y una ejecución intermedia descartada, pero aún falta una omisión real con puntajes coherentes. Algunas rúbricas generadas describen la claridad de la *pregunta* en vez de la respuesta y pueden inflar puntajes, sobre todo razonamiento. Se requiere otro incremento de calidad de rúbricas y evaluación de respuestas parciales antes de utilizar puntajes sin revisión humana.

## Pruebas

`tests/test_entrevista_texto.py` y `tests/test_entrevista_llm.py` pueden ejecutarse con `python -m unittest discover -s tests -p 'test_entrevista*.py'`, con `src` en `PYTHONPATH` si el paquete no está instalado en modo editable. El 5 de diciembre de 2026 pasaron **31 pruebas sin Internet**. Cubren los cinco contratos, referencias versionadas, rúbricas, puntajes, omisiones estructuradas, citas/IDs inválidos, un reintento de corrección, conexión, JSON inválido, respuestas pendientes y preservación del motor de reglas. Son pruebas con proveedor simulado; la prueba real se documenta por separado arriba.
