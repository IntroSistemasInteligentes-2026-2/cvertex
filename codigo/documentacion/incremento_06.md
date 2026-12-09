# Incremento 06: asistente de vacantes integrado

## Objetivo y alcance

El asistente explica una vacante del **top 5 calculado por la API** para un perfil `PerfilDTO`. Utiliza el catálogo sintético y el ranking TF-IDF ya existentes. Las evidencias se recuperan de campos estructurados; Qwen3 redacta la explicación en español. No se agregó un recomendador, un índice vectorial ni persistencia de conversaciones.

El flujo es `PerfilDTO → ServicioRecomendacion → vacante del top 5 → recuperar_evidencias → Qwen3/Ollama → validar explicación → POST /asistente/consultar → interfaz`. El Notebook 06 importa `ServicioAsistente` y `ProveedorOllama`, exactamente los componentes que usa el controlador.

## Arquitectura y relación con recomendaciones

| Módulo | Responsabilidad |
| --- | --- |
| `app/domain/asistente_dto.py` | DTO versionados de consulta, evidencia y explicación. |
| `app/service/asistente/evidencias.py` | Verificar cadena perfil–ranking–resultado–vacante y recuperar hechos con procedencia. |
| `app/service/asistente/llm.py` | Transporte HTTP a Ollama, comprobación de disponibilidad del modelo y parámetros de inferencia. |
| `app/service/asistente/servicio.py` | Recalcular el ranking, validar selección, construir contexto, pedir JSON a Qwen3 y validar la salida. |
| `app/controllers/asistente.py` | Ruta HTTP y dependencia inyectable. |
| `app/service/recomendacion/servicio.py` | `obtener_vacante(id, versión)` expone el registro catalogado sin cambiar el algoritmo TF-IDF. |

El cliente entrega el perfil, ID y versión de la vacante, y la pregunta. El servidor **recalcula** el top 5 con `ServicioRecomendacion.recomendar` y consulta la vacante exacta en su catálogo; no acepta rankings ni evidencias arbitrarios del cliente. La selección debe aparecer una sola vez en el ranking obtenido para ese perfil. Como no existe sesión ni persistencia de rankings, `ejecucion_id` identifica la ejecución recalculada para la consulta, no garantiza ser el mismo ID de la solicitud previa a `/recomendaciones`.

## Contratos y recuperación de evidencias

La solicitud `ConsultaAsistenteDTO` usa `version_esquema: "1.0.0"`, `perfil: PerfilDTO`, `vacante_id`, `version_vacante` y `pregunta` (1–500 caracteres, no vacía). El contrato es nuevo y no altera los contratos públicos de recomendaciones o entrevistas. La respuesta `ExplicacionAsistenteDTO` contiene `estado` (`respondida` o `informacion_insuficiente`), `respuesta`, `evidencias`, `advertencias`, identificadores y versiones de perfil/vacante, `ejecucion_id`, método de recomendación, modelo/digest, versión de prompt, intentos y segundos de inferencia.

Cada `EvidenciaAsistenteDTO` contiene `evidencia_id`, `origen` (`perfil`, `vacante` o `recomendacion`), `campo`, `entidad_id`, `version` y `valor`. El ID deriva de SHA-256 sobre origen, campo, entidad, versión y valor. Se recuperan habilidades, cargo objetivo, meses y descripción de experiencia del perfil; cargo, texto, requisitos de habilidades y experiencia de la vacante; similitud, posición y comprobaciones del resultado. Los campos vacíos no generan evidencia. La ampliación posterior para educación, ubicación y modalidad se describe en la sección de endurecimiento.

`sin_evidencia` significa que el perfil no demuestra el requisito; no permite afirmar que el candidato no posee la habilidad. `no_cumple` solo procede de una comprobación numérica documentada. La similitud TF-IDF mide semejanza textual, no probabilidad de contratación. La ausencia de experiencia, habilidades, salario o empleador se comunica como información faltante cuando la pregunta requiere esos datos. La recuperación estructurada fue suficiente para este catálogo pequeño; una base vectorial añadiría complejidad sin resolver la procedencia de los hechos.

## Qwen3 y validación

El modelo configurado es `qwen3:4b-instruct-2507-q4_K_M` en `http://127.0.0.1:11434`. El proveedor consulta `/api/tags` para verificarlo y usa `/api/chat` con JSON schema, temperatura 0, `num_ctx=4096`, `num_predict=1024` y tiempo límite predeterminado de 180 s. Se puede configurar mediante `CVERTEX_OLLAMA_URL`, `CVERTEX_OLLAMA_MODELO` y `CVERTEX_OLLAMA_TIMEOUT`. No se descarga ningún modelo al ejecutar las pruebas automatizadas.

El prompt de sistema separa instrucciones de los datos JSON no confiables. La salida se analiza como JSON estricto: se rechazan claves duplicadas, constantes no JSON, campos inesperados, tipos incorrectos, estados inválidos, texto vacío, IDs inexistentes o duplicados y hechos básicos no sustentados. Los IDs citados en la prosa deben existir; si el modelo omite uno del arreglo estructurado, el servidor lo agrega a la lista pública **solo después de comprobar que existe en el contexto recuperado**. Ningún valor de evidencia se toma del modelo. Se verifica además la distinción `sin_evidencia`/`no_cumple`, la atribución indebida de un área de experiencia a meses genéricos y el uso de `informacion_insuficiente` cuando faltan datos. Una salida inválida recibe como máximo un intento de corrección con el error concreto. El fallo final produce HTTP 502; Ollama o el modelo ausente producen 503; el tiempo agotado, 504.

Las referencias verificadas no prueban por sí solas todas las inferencias del lenguaje natural. La revisión humana sigue siendo necesaria para usos importantes. Las advertencias públicas sobre falta de datos se derivan del contexto determinista, no de texto libre del modelo.

## API e interfaz

`POST /asistente/consultar` recibe, por ejemplo:

```json
{
  "version_esquema": "1.0.0",
  "perfil": {"perfil_id": "perfil_demo", "habilidades": ["Python", "SQL"], "cargo_objetivo": "Analista de datos junior"},
  "vacante_id": "vacante_sint_001",
  "version_vacante": 1,
  "pregunta": "¿Qué requisitos de esta vacante demuestra mi perfil?"
}
```

El ID de vacante es ilustrativo: debe aparecer en el top 5 calculado para el perfil concreto. La API devuelve 404 para ID/versión inexistente y 422 para pregunta inválida o selección ajena al top 5. La página `app/static/index.html` permite usar la carga de CV existente o introducir un perfil JSON preparado cuando Jobicy no está disponible. Conserva la revisión del perfil y el listado de recomendaciones, permite seleccionar una vacante, formular una pregunta y muestra respuesta, advertencias y fuentes mediante `textContent`.

Para iniciar la API en Windows: `.\.venv\Scripts\python.exe -m uvicorn main:app --reload`. Abre la página local, carga o pega un perfil, revisa sus campos, obtiene recomendaciones, selecciona una y consulta. El perfil preparado permite probar el asistente sin reparar Jobicy.

## Notebook 06

`notebooks/06_asistente_vacantes.ipynb` carga un perfil sintético del conjunto existente, calcula el ranking con el servicio real y presenta evidencias deterministas de cinco preguntas (compatibilidad, habilidades, requisitos, experiencia y datos faltantes). Sin `CVERTEX_ASISTENTE_LLM=1`, no ejecuta ni simula inferencia. Con esa variable en `1`, consulta Qwen3 mediante `ServicioAsistente` y valida `ExplicacionAsistenteDTO`; `CVERTEX_ASISTENTE_CANTIDAD` limita el número de preguntas de 1 a 5. El notebook no contiene una implementación propia de recuperación ni de generación.

## Pruebas y observaciones

En la primera entrega, las pruebas simuladas usaron proveedores dobles y **no demostraron calidad de Qwen3**. Cubrieron procedencia, versiones, selección, campos ausentes, referencias inventadas, JSON inválido, instrucciones en datos, un reintento, conexión, tiempo agotado y errores HTTP con `TestClient`. La suite de entonces aprobó **249 pruebas y 10 subpruebas**. El resultado actualizado de la suite figura en la sección de endurecimiento.

Las primeras pruebas reales con Qwen3 expusieron errores de calidad: una salida atribuyó seis meses genéricos al análisis de datos; otra confundió `sin_evidencia` con `no_cumple`, y otra omitió de la lista estructurada una fuente que sí citó en la prosa. Los registros se conservan en directorios separados de `salidas/asistente/`. **Esas salidas rechazadas no cuentan como explicaciones válidas.** Los resultados finales de inferencia real se detallan a continuación.

### Resultado real de la primera entrega

El 6 de diciembre de 2026 se ejecutó el modelo local `qwen3:4b-instruct-2507-q4_K_M` (digest `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`) contra `vacante_sint_001`, «Analista de datos junior». Los registros completos, incluidas las salidas brutas de Qwen3, están en `salidas/asistente/20261206T111311745341Z_ef3b5073/prueba_qwen3.json` (primer caso, prompt v5) y `salidas/asistente/20261206T111710519077Z_fe5985ad/prueba_qwen3_v6.json` (segundo caso final, prompt v6). Los perfiles usados son **sintéticos y controlados**; no proceden de Jobicy ni de una persona real.

| Caso | Datos del perfil | Pregunta | Estado | Fuentes | Intentos | Tiempo de inferencia |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Evidencia suficiente (prompt v5) | Python, SQL, 6 meses y texto «Durante seis meses analice datos de ventas con Python y SQL.» | «¿Por qué recomiendas esta vacante? Explica las habilidades y la experiencia.» | `respondida` | 12 | 1 | 107,22 s |
| Información faltante (prompt v6) | Python, SQL; sin meses ni descripción de experiencia | «¿Qué experiencia de mi perfil respalda esta recomendación?» | `informacion_insuficiente` | 2 | 2 | 39,55 s |

En el primer caso, Qwen3 relacionó las habilidades declaradas con `habilidades_requeridas`, los seis meses y su descripción con `experiencia_minima_meses=6`, y aclaró el puntaje TF-IDF de aproximadamente 0,701 y la posición 1. Ejemplos de fuentes devueltas: `evidencia_7946b20d125ee2fb80ad` (`perfil.habilidades[0] = Python`), `evidencia_c735bd8279d7836499e2` (`perfil.experiencia_texto`) y `evidencia_534f3da18abe27335e61` (`vacante.experiencia_minima_meses = 6`). Todos los IDs de evidencia que aparecen en la explicación están presentes en las fuentes verificadas de la respuesta.

En el segundo caso, Qwen3 declaró que no se puede verificar la experiencia y citó el mínimo de seis meses de la vacante y la comprobación `sin_evidencia` del ranking. El primer intento se rechazó y el segundo indicó correctamente que la comprobación procede del ranking: «El requisito de al menos 6 meses de experiencia no puede verificarse debido a la ausencia de información en el perfil». La primera ejecución con prompt v5 había atribuido esa comprobación al perfil; se conservó como resultado histórico, se agregó un control de procedencia y se volvió a probar con prompt v6. Esta prueba demuestra reconocimiento de información insuficiente, sin declarar incumplimiento.

También se ejecutó `POST /asistente/consultar` con `TestClient` y el proveedor **real**, usando el prompt v6, para la pregunta «¿Qué habilidades coinciden con los requisitos de esta vacante?». Respondió HTTP 200, estado `respondida`, seis fuentes verificadas, un intento y 38,26 s. La respuesta identificó Python y SQL en el perfil y la vacante, y citó las dos comprobaciones `cumple` del ranking. `GET /` devolvió HTTP 200. En esa primera entrega, la interfaz se comprobó estáticamente y por el contrato HTTP; la verificación posterior en Edge se documenta más adelante.

La ejecución determinista de las tres celdas de código del Notebook 06 se completó sin Ollama y mostró evidencias para las cinco preguntas. `nbformat`/`nbclient` no están instalados en el entorno virtual, por lo que esa verificación ejecutó las celdas desde el JSON del notebook, no mediante un kernel Jupyter real.

## Limitaciones y siguientes pasos

- El catálogo actual es sintético. La calidad de una explicación depende de la calidad del perfil y sus datos documentados.
- El backend no conserva sesiones ni un ranking previo del usuario. Por eso valida la selección recalculando el top 5; un cambio de catálogo entre solicitudes puede cambiarla.
- La validación semántica automática cubre errores concretos, pero no garantiza que cada frase redactada por Qwen3 sea fiel a todas las fuentes. En caso de duda, se devuelve un error controlado.
- La primera prueba real con información insuficiente dejó una imprecisión de procedencia («en el perfil» para una comprobación del ranking). Un control nuevo la rechaza y la repetición real con prompt v6 corrigió el caso concreto; pueden existir otras formas de atribución incorrecta que aún requieren revisión humana.
- La carga de PDF depende de Jobicy y está bloqueada en este entorno; el perfil JSON permite validar el incremento de forma independiente.
- La API de entrevistas 07 y voz 08 queda para incrementos posteriores. El asistente usa `app/service/` y el evaluador textual sigue separado de este módulo.

## Endurecimiento de fundamentación y validación final (6 de diciembre de 2026)

### Debilidades corregidas

La validación previa aceptaba una cita existente aunque correspondiera a otro requisito. También permitía que un `no_cumple` de experiencia justificara una frase sobre una habilidad `sin_evidencia`, omitía educación, ubicación y modalidad, y limitaba a diez los IDs estructurados aunque añadía otros diez desde la prosa sin un límite común.

`app/service/asistente/fundamentacion.py` comprueba afirmaciones críticas mediante las `ComprobacionRequisitoDTO` del ranking y sus fuentes exactas. Para «Python coincide» exige la comprobación `cumple` de Python o el par de campos Python del perfil y la vacante; una comprobación de SQL no sirve. Para experiencia mínima, compara el estado y exige la comprobación numérica o los meses de ambas entidades. `no_cumple`, `sin_evidencia` y `cumple` se verifican por requisito. Las conclusiones globales sobre requisitos necesitan que **todos los requisitos mencionados** tengan ese estado y fuentes pertinentes. Los meses atribuidos al perfil se contrastan con `experiencia_meses`; no pueden deducirse de los meses requeridos por la vacante. Una coincidencia de educación no se declara formalmente, porque el recomendador no calcula ese requisito. Ubicación y modalidad solo pueden presentarse como coincidencia de preferencias cuando ambos campos existen, coinciden y están citados.

La recuperación añade `educacion_texto`, `ubicaciones_preferidas`, `modalidades_preferidas`, `ubicacion` y `modalidad`, con entidad y versión. La selección de fuentes une los temas de preguntas combinadas. Los avisos de información faltante consultan los campos correspondientes y, para educación, salario o empresa, también el texto disponible de la vacante. La detección de temas admite varias expresiones equivalentes; sigue siendo una regla lingüística acotada, no comprensión semántica general. Los datos de la vacante nunca se atribuyen al perfil.

El esquema interno del LLM y el validador fijan **20 IDs como máximo**. Si la respuesta menciona un ID existente en la prosa que falta en `evidencia_ids`, se incorpora a las fuentes públicas solo si la unión no supera 20; si supera el límite, se rechaza para corrección. Ninguna referencia se descarta silenciosamente. Los contratos públicos `1.0.0` no cambiaron. El prompt final es `asistente_vacantes_v7`. Tras una consulta HTTP errónea, la interfaz limpia respuesta, advertencias y fuentes anteriores antes de mostrar el error.

### Pruebas automatizadas y regresión

`.\.venv\Scripts\python.exe -m pytest -q`: **263 pruebas y 10 subpruebas aprobadas**. Los casos nuevos usan proveedores simulados para comprobar afirmaciones falsas con IDs verdaderos, requisito equivocado, incumplimiento numérico real, meses de vacante atribuidos al perfil, coincidencia de modalidad sin preferencia, fuentes de educación/ubicación/modalidad, información faltante, citas de la prosa que superan el límite y falsas alarmas léxicas del validador. La suite incluye regresiones de recomendación y API. Una prueba ejecuta las tres celdas de código del Notebook 06 en modo determinista; no invoca Ollama. `node --check` pasó para el JavaScript de la interfaz y `git diff --check` no encontró problemas.

Estas pruebas simuladas verifican contratos y controles. **No se presentan como inferencia de Qwen3.**

### Inferencia real con el prompt v7

Se utilizó el modelo local `qwen3:4b-instruct-2507-q4_K_M` sobre `vacante_sint_001` y perfiles sintéticos controlados. Las salidas rechazadas se conservaron en carpetas distintas; no se contaron como éxito. Una versión temprana del control confundió la etiqueta `evidencia_id` con una cita y la palabra «cumplimiento» con «cumple». Las pruebas de regresión añadidas fijan ambas correcciones. El primer intento de la consulta insuficiente afirmó incorrectamente que el requisito «no está cumplido»; fue rechazado, y el único reintento lo corrigió.

| Caso | Resultado real | Fuentes verificadas | Intentos | Tiempo | Registro |
| --- | --- | ---: | ---: | ---: | --- |
| Python, SQL y seis meses con descripción documentada; «¿Qué habilidades y experiencia cumplen los requisitos?» | `respondida` | 11 | 1 | 50,30 s | `salidas/asistente/20261206T115253913773Z_c6af4f91/validacion_fundamentacion.json` |
| Python y SQL sin experiencia ni meses; «¿Qué experiencia demuestra mi perfil?» | `informacion_insuficiente` | 4 | 2 | 47,84 s | `salidas/asistente/20261206T115608913309Z_41c185bd/validacion_insuficiente.json` |

La primera explicación relacionó Python, SQL y seis meses con las tres comprobaciones `cumple` correctas. La segunda explicó que el mínimo de seis meses **no puede verificarse** y citó la comprobación `sin_evidencia`. Las salidas finales se volvieron a validar con el validador posterior a las correcciones focalizadas: ambas pasaron la reproducción sin llamar de nuevo al modelo. La reproducción no se cuenta como una inferencia adicional.

### Recorrido en navegador

Se abrió la aplicación en **Microsoft Edge real, en modo headless y controlada mediante CDP**, sin Jobicy. Se introdujo un perfil JSON con Python y SQL, se obtuvieron cinco recomendaciones y se seleccionó «Analista de datos junior» (`vacante_sint_001`). La pregunta sobre habilidades mostró respuesta y seis fuentes (perfil, vacante y comprobaciones del ranking). La pregunta sobre experiencia no documentada mostró `informacion_insuficiente`, cuatro fuentes y dos advertencias. Una consulta de 501 caracteres mostró «String should have at most 500 characters». Tras ajustar la interfaz, se verificó de nuevo en Edge que ese error elimina una respuesta y fuentes anteriores. El recorrido y la captura visual inspeccionada están en `salidas/asistente/browser_1796558265153/recorrido.json` e `interfaz.png`.

Esta fue una interacción automatizada en un navegador real y una inspección visual de la captura; no una sesión humana en una ventana visible. El PDF y Jobicy no formaron parte de la prueba.

### Límites que permanecen

- El validador cubre afirmaciones estructuradas específicas, no todas las paráfrasis posibles. Puede rechazar una explicación correcta o pasar una interpretación no cubierta por sus patrones; las decisiones laborales siguen requiriendo revisión humana.
- Educación no tiene una comprobación formal en el recomendador. Ubicación y modalidad se comparan como preferencias exactas, sin equivalencias geográficas ni políticas de contratación.
- La presencia de un término salarial o empresarial en el texto de la vacante evita un aviso falso de ausencia, pero no equivale a extraer ni verificar una cifra o entidad de forma estructurada.
- El catálogo y los perfiles de validación son sintéticos. La selección del top 5 se recalcula en cada consulta porque no hay sesión persistente.

## Correcciones finales de fundamentación

### Problemas y solución acotada

El control anterior aplicaba una comprobación de habilidad solo si la frase incluía palabras como «requisito» o «habilidad». Por eso «SQL coincide con la vacante» podía pasar pese a que SQL estuviera en `sin_evidencia`. Además, asignaba un solo estado a una oración completa: «Python cumple, pero SQL no se puede verificar» podía tratarse como si ambos fragmentos afirmaran lo mismo.

`fundamentacion.py` verifica ahora toda afirmación de coincidencia, cumplimiento, incumplimiento o incertidumbre que mencione una habilidad requerida concreta, incluso sin la palabra «requisito». Para una coincidencia exige la comprobación `cumple` de **esa** habilidad o los campos concordantes del perfil y la vacante. Una mención neutral de una habilidad requerida exige el campo de la vacante; atribuirla al perfil exige el campo del perfil. `sin_evidencia` permite expresar que no puede verificarse, pero no que el candidato carece de la habilidad o la incumple. La validación de meses, estados de experiencia, modalidad, ubicación, referencias y reintento permanece activa.

La segmentación solo separa puntos, punto y coma, «pero» y conectores «y» o comas que introducen otra afirmación autónoma de una habilidad conocida. Conserva juntos sujetos coordinados como «Python y SQL cumplen»; no divide todas las comas ni pierde la negación. Las afirmaciones «cumple todos los requisitos» verifican el conjunto completo de comprobaciones pertinentes. Este control cubre patrones concretos, no analiza semánticamente cualquier oración en español.

| Afirmación con Python `cumple` y SQL `sin_evidencia` | Resultado |
| --- | --- |
| «SQL coincide con la vacante»; «SQL no cumple la vacante» | Rechazadas, incluso con un ID verdadero de SQL. |
| «Python coincide con la vacante» | Aceptada con comprobación de Python o sus dos campos concordantes. |
| «SQL es una habilidad requerida por la vacante» | Aceptada con el campo de la vacante; no prueba nada sobre el perfil. |
| «No se puede verificar si SQL coincide» | Aceptada con la comprobación `sin_evidencia` de SQL. |
| «Python cumple el requisito, pero SQL no se puede verificar» | Aceptada con las dos comprobaciones; también con punto o punto y coma. |
| «Python cumple, pero SQL también cumple»; «Python y SQL cumplen los requisitos» | Rechazadas por la comprobación de SQL. |
| «No puede afirmarse que SQL cumpla el requisito» | Aceptada como incertidumbre, no como incumplimiento. |

### Trazabilidad del ranking

`resumen_ranking` conserva método, puntaje y posición, y `recuperar_evidencias()` conserva siempre **sus tres evidencias** incluso cuando filtra otros campos para una pregunta concreta. Las comprobaciones del resumen siguen procediendo exclusivamente de las comprobaciones presentes en el contexto. Las afirmaciones que dan un puntaje numérico o una posición deben citar su evidencia correspondiente; un ID de otro campo no basta. Se eligió mantener esas tres fuentes disponibles porque evita alterar la estructura del prompt y los contratos públicos `1.0.0`. No se añadieron sesiones ni persistencia.

### Pruebas y compatibilidad

Las pruebas **con proveedor simulado** añadidas en `tests/test_asistente.py` cubren los casos de habilidad y cláusulas anteriores mediante tablas parametrizadas, menciones neutrales, negación, afirmación global, método/puntaje/posición y fuentes equivocadas. La suite completa aprobó **285 pruebas y 10 subpruebas**. Las pruebas existentes verifican además API FastAPI, recomendador, Notebook 06, errores HTTP, JSON, referencias, experiencia, educación, modalidad, ubicación e información faltante.

Se **reprodujeron sin inferencia nueva** las dos salidas reales guardadas con el prompt `asistente_vacantes_v7`: `salidas/asistente/20261206T115253913773Z_c6af4f91/validacion_fundamentacion.json` (`respondida`, 11 fuentes) y `salidas/asistente/20261206T115608913309Z_41c185bd/validacion_insuficiente.json` (`informacion_insuficiente`, cuatro fuentes). Se reconstruyó el contexto completo con el perfil y la vacante guardados, el recomendador actual y el `ejecucion_id` original; ambas respuestas pasaron el nuevo validador (15 y siete evidencias disponibles, respectivamente). No se editó ningún resultado histórico ni se volvió a llamar a Qwen3 para este cierre.

### Límite restante

Una frase fuera de los patrones cubiertos puede requerir revisión humana. La existencia de referencias válidas sigue sin ser una garantía universal de fidelidad semántica; estos controles verifican solo relaciones estructuradas que el recomendador calcula y menciones concretas de sus fuentes. El catálogo de validación continúa siendo sintético.

## Estado del incremento

**Funcional y verificado para el prototipo con perfiles JSON y catálogo sintético.** Se comprobó el servicio, la API y el recorrido en navegador con Qwen3 real, fuentes visibles, información insuficiente y errores controlados. La fundamentación automática está acotada a los hechos estructurados anteriores; no sustituye una revisión humana de explicaciones libres ni resuelve la carga de PDF dependiente de Jobicy.
